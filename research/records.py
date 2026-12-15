"""Summarize local v1/v2 Lab Record lines or a single-entity HA history CSV."""

import argparse
import csv
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import chain
from pathlib import Path

STATES = ("waiting", "off", "unknown", "unavailable")
METHODS = (*"ABCDE", "R2", "R4")
RATE_FIELDS = (10, 11, 12, 13, 14, 19, 20)


def number(value, low, high, *, integer=False, nullable=False):
    if nullable and value.lower() in {"nan", "-nan"}:
        return None
    pattern = r"[0-9]+" if integer else r"[0-9]+(?:\.[0-9]+)?"
    if not re.fullmatch(pattern, value):
        raise ValueError("unexpected numeric field")
    result = int(value) if integer else float(value)
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError("numeric field out of bounds")
    return result


def decode(fields):
    """Match publish_research_ in checkbaby_mr60bha2.cpp and ResearchSweep."""
    if not fields or (fields[0], len(fields)) not in (("v1", 19), ("v2", 23)):
        raise ValueError("unsupported record layout")
    adaptive = fields[0] == "v2"
    if fields[3] not in ("I", "A"):
        raise ValueError("unsupported record layout or profile")
    number(fields[1], 0, 999999, integer=True)
    end = number(fields[2], 0, math.inf)
    profile = fields[3]
    mask = number(fields[4], 1, 113 if adaptive else 31, integer=True)
    if adaptive and (profile != "I" or mask not in (49, 113)):
        raise ValueError("unsupported adaptive preset")
    window = number(fields[5], 6, 12)
    radius = number(fields[6], 0.01, 0.04)
    minimum = number(fields[7], 0.25, 0.95)
    n = number(fields[8], 16, 256, integer=True)
    span = number(fields[9], 5, end)
    number(fields[18], 0, 2**32 - 1, integer=True)
    # The window is published to 2 decimals and span to 3 decimals.
    if span > window + 0.00551 or span > (n - 1) * 0.15 + 0.00052:
        raise ValueError("inconsistent window, span or sample count")
    limits = (19.8, 90) if profile == "I" else (9, 36)
    rates = [number(v, *limits, nullable=True) for v in fields[10:15]]
    # A and B use the full accepted window even if the configured suffix
    # for the other methods is below 8 Hz and cannot yield a fit.
    if span > (n - 1) / 8 + 0.00052 and any(v is not None for v in rates[2:]):
        raise ValueError("fit on sparsely sampled suffix")
    for i, rate in enumerate(rates):
        enabled = mask & (1 << i)
        if not enabled and rate is not None:
            raise ValueError("disabled method has a rate")
        if enabled and i == 0 and rate is None:
            raise ValueError("enabled baseline missing from completed record")
        if i >= 2:
            fit = number(fields[13 + i], 0, 1, nullable=True)
            # Fit and threshold have 4 and 3 decimals respectively.
            if (rate is None) != (fit is None) or (
                fit is not None and fit + 0.00056 < minimum
            ):
                raise ValueError("inconsistent fit")
    if adaptive:
        r2, r4 = (number(v, *limits, nullable=True) for v in fields[19:21])
        if r4 is not None and (mask != 113 or r2 is None):
            raise ValueError("unexpected R4 estimate")
        if span < 7 and mask == 113 and r2 != r4:
            raise ValueError("unexpected change on short support")
        if r2 is not None and span > (n - 1) / 8 + 0.00052:
            raise ValueError("adaptive estimate on sparse support")
        tick = number(fields[21], 0, 2**64 - 1, integer=True)
        sent = number(fields[22], tick, 2**64 - 1, integer=True)
        if end * 1000 > tick + 0.0001 or sent - tick >= 3000:
            raise ValueError("impossible adaptive publication")
        rates.extend((r2, r4))
    return (profile, mask, window, radius, minimum), rates


@dataclass
class Comparison:
    enabled: int = 0
    abstained: int = 0
    paired: int = 0
    total: float = 0
    absolute: float = 0

    def add(self, value, baseline):
        self.enabled += 1
        if value is None:
            self.abstained += 1
        elif baseline is not None:
            self.paired += 1
            self.total += value - baseline
            self.absolute += abs(value - baseline)


def summarize(stream):
    rows = csv.reader(stream, strict=True)
    first = next((row for row in rows if row), [])
    header = [s.strip().lower() for s in first]
    history = "state" in header
    if history:
        if header.count("state") != 1 or header.count("entity_id") > 1:
            raise ValueError("ambiguous CSV header")
        state = header.index("state")
        entity = header.index("entity_id") if "entity_id" in header else None
    groups = defaultdict(lambda: defaultdict(Comparison))
    counts = Counter()
    source = None
    for row in rows if history else chain([first], rows):
        if not row:
            continue
        if history:
            if len(row) != len(header):
                raise ValueError("malformed history CSV row")
            if entity is not None:
                if source is None:
                    source = row[entity]
                if not source or row[entity] != source:
                    raise ValueError("export one Lab Record entity per file")
            row = row[state].split(",")
        if len(row) == 1 and row[0] in STATES:
            counts[row[0]] += 1
            continue
        try:
            config, rates = decode(row)
        except ValueError:
            counts["invalid"] += 1
            continue
        counts["valid"] += 1
        for i, method in enumerate(METHODS):
            if config[1] & (1 << i):
                groups[config][method].add(rates[i], None if i == 0 else rates[0])
    return counts, groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        with args.file.open(encoding="utf-8-sig", newline="") as stream:
            counts, groups = summarize(stream)
    except (ValueError, csv.Error, OSError) as exc:
        parser.error(str(exc))
    print(" ".join(f"{key}={counts[key]}" for key in ("valid", *STATES, "invalid")))
    print("Same-row differences in cycles/min. A is a comparator, not ground truth.")
    for (profile, mask, window, radius, minimum), methods in groups.items():
        print(
            f"profile={profile} mask={mask} window_s={window} radius_hz={radius} min_fit={minimum}"
        )
        for method, stats in methods.items():
            n = stats.paired
            delta = (
                f"mean(X-A)={stats.total / n:+.3f} mean|X-A|={stats.absolute / n:.3f}"
                if n
                else "n/a"
            )
            print(
                f"  {method} abstained={stats.abstained}/{stats.enabled} pairs={n} {delta}"
            )
    return int(bool(counts["invalid"]))


if __name__ == "__main__":
    raise SystemExit(main())
