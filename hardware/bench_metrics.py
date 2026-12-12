"""Compare synchronized bench reference intervals with observed events, in milliseconds."""

import argparse
import csv
import json
import math
from pathlib import Path


def load(path, headers):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != headers:
            raise ValueError(f"Expected columns {headers}")
        for row in rows:
            if None in row or not all(row.values()):
                raise ValueError(f"Incomplete or extra fields at line {rows.line_num}")
            yield row


def compare(reference, observed):
    """Match events once, inside half-open bench intervals. Keep late or extra events visible."""
    expected = {"motion": None, "interference": None, "still": "hint", "outage": "fault"}
    intervals = []
    for row in load(reference, ["start_ms", "end_ms", "condition"]):
        start, end = int(row["start_ms"]), int(row["end_ms"])
        if start != (intervals[-1][1] if intervals else 0) or end <= start:
            raise ValueError("Reference must start at zero and partition the entire run")
        intervals.append((start, end, expected[row["condition"]]))
    if not intervals:
        raise ValueError("Missing reference")
    stats = {kind: {"expected": sum(i[2] == kind for i in intervals),
                    "missed": 0, "unexpected": 0, "duplicates": 0,
                    "latency_ms": [], "p95_ms": None} for kind in ("hint", "fault")}
    matched = set()
    index, previous = 0, -1
    for row in load(observed, ["at_ms", "event"]):
        now, event = int(row["at_ms"]), row["event"]
        if event not in stats or not previous <= now < intervals[-1][1] or now < 0:
            raise ValueError("Unknown event, unordered timestamp or event outside capture")
        previous = now
        while now >= intervals[index][1]:
            index += 1
        start, _, kind = intervals[index]
        if kind != event:
            stats[event]["unexpected"] += 1
        elif index in matched:
            stats[event]["duplicates"] += 1
        else:
            matched.add(index)
            stats[event]["latency_ms"].append(now - start)
    for count in stats.values():
        delays = sorted(count["latency_ms"])
        count["missed"] = count["expected"] - len(delays)
        if delays:
            count["p95_ms"] = delays[math.ceil(0.95 * len(delays)) - 1]
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("observed", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.reference, args.observed), indent=2))

