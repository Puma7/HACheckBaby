"""Score one synchronized bench rate stream against two mechanical references."""

import argparse
import csv
import json
import re
from fractions import Fraction
from pathlib import Path

TOLERANCE_CPM = 2
OUTCOMES = (
    "matched",
    "rival",
    "rival_harmonic",
    "ambiguous",
    "neither",
    "withheld",
    "missing",
)


def rows(path, header):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != header:
            raise ValueError(f"{path}: expected columns {header}")
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"{path}: wrong field count at line {reader.line_num}")
            yield row


def milliseconds(value):
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError("Expected integer milliseconds from zero")
    return int(value)


def rate(value, absent):
    if value == absent:
        return None
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError(f"Expected a positive decimal rate or {absent}")
    result = Fraction(value)
    if result <= 0:
        raise ValueError(f"Expected a positive decimal rate or {absent}")
    return result


def classify(value, target, rival, orders):
    """Report compatible frequencies only. Coincidences never break ties."""
    if value is None:
        return "withheld"
    hit = target is not None and abs(value - target) <= TOLERANCE_CPM
    if rival is not None:
        for order in orders:
            if abs(value - order * rival) <= TOLERANCE_CPM:
                if hit:
                    return "ambiguous"
                return "rival" if order == 1 else "rival_harmonic"
    return "matched" if hit else "neither"


def compare(reference, observed, tick_ms, *, rival_harmonics=False):
    if type(tick_ms) is not int or tick_ms <= 0:
        raise ValueError("A positive integer tick period is required")
    orders = [1, 2, 3, 4] if rival_harmonics else [1]
    intervals = []
    boundary = 0
    for row in rows(reference, ["start_ms", "end_ms", "target_cpm", "rival_cpm"]):
        start, end = map(milliseconds, row[:2])
        if start != boundary or end <= start:
            raise ValueError("Reference must partition the run from zero")
        target, rival = (rate(v, "none") for v in row[2:])
        # Count grid points in [start, end), including ticks with no log entry.
        expected = (end - 1) // tick_ms - (start - 1) // tick_ms
        counts = dict.fromkeys(OUTCOMES, 0)
        counts.update(expected=expected, missing=expected)
        segment = {
            "start_ms": start,
            "end_ms": end,
            "target_cpm": row[2],
            "rival_cpm": row[3],
            "counts": counts,
        }
        intervals.append((segment, target, rival))
        boundary = end
    if not intervals:
        raise ValueError("Missing reference")

    previous = -1
    index = 0
    for at, reading in rows(observed, ["at_ms", "rate_cpm"]):
        now = milliseconds(at)
        if not previous < now < boundary or now % tick_ms:
            raise ValueError("Expected strictly increasing ticks on the capture grid")
        previous = now
        while now >= intervals[index][0]["end_ms"]:
            index += 1
        segment, target, rival = intervals[index]
        counts = segment["counts"]
        outcome = classify(rate(reading, "withheld"), target, rival, orders)
        counts["missing"] -= 1
        counts[outcome] += 1

    reports = [segment for segment, _, _ in intervals]
    return {
        "tick_ms": tick_ms,
        "tolerance_cpm": TOLERANCE_CPM,
        "rival_orders": orders,
        "totals": {
            key: sum(item["counts"][key] for item in reports)
            for key in ("expected", *OUTCOMES)
        },
        "intervals": reports,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("observed", type=Path)
    parser.add_argument("--tick-ms", required=True, type=milliseconds)
    parser.add_argument(
        "--rival-harmonics", action="store_true", help="include orders 2 through 4"
    )
    args = parser.parse_args()
    try:
        result = compare(
            args.reference,
            args.observed,
            args.tick_ms,
            rival_harmonics=args.rival_harmonics,
        )
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
