"""Join a single synchronized bench session, controller snapshots and HA arrivals."""

import argparse
import csv
import json
import runpy
from collections import Counter
from fractions import Fraction
from pathlib import Path

from source_metrics import classify, milliseconds, rate, rows

RECORDS = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "research/records.py")
)
METHODS = RECORDS["METHODS"]


def clock(path, uncertainty, ppm):
    """Fit endpoint anchors and test independent interior markers. Never extrapolate."""
    pairs = [
        tuple(map(milliseconds, row))
        for row in rows(path, ["controller_ms", "bench_ms"])
    ]
    if len(pairs) < 3 or any(
        a >= c or b >= d for (a, b), (c, d) in zip(pairs, pairs[1:])
    ):
        raise ValueError("Need three or more increasing synchronization pairs")
    (lo, start), (hi, end) = pairs[0], pairs[-1]
    slope = Fraction(end - start, hi - lo)
    if abs(slope - 1) * 1000000 > ppm:
        raise ValueError("Clock drift exceeds budget")

    def convert(t):
        if not lo <= t <= hi:
            raise ValueError("Time outside synchronization anchors")
        return start + (t - lo) * slope

    worst = max(abs(convert(a) - b) for a, b in pairs)
    if worst > uncertainty:
        raise ValueError("Clock residual exceeds uncertainty")
    return convert, dict(
        drift_ppm=float((slope - 1) * 1000000),
        max_residual_ms=float(worst),
        uncertainty_ms=uncertainty,
        anchors=len(pairs),
    )


def reference(path):
    intervals = []
    edge = 0
    for a, b, x, y in rows(path, ["start_ms", "end_ms", "target_cpm", "rival_cpm"]):
        start, end = milliseconds(a), milliseconds(b)
        if start != edge or start >= end:
            raise ValueError("Reference must partition the run from zero")
        intervals.append((start, end, rate(x, "none"), rate(y, "none")))
        edge = end
    if not intervals:
        raise ValueError("Missing reference")
    return intervals


def on_grid(path, first, tick, end, convert, uncertainty):
    """Only independently logged heartbeat IDs may establish a new record."""
    previous = -1
    epoch = None
    last_controller = -1
    snapshots = {}
    for at, ident, controller, published, state in rows(
        path, ["at_ms", "id", "controller_ms", "published_ms", "state"]
    ):
        at, ident, controller = map(milliseconds, (at, ident, controller))
        index, rem = divmod(at - first, tick)
        if (
            rem
            or index < 0
            or at >= end
            or at <= previous
            or controller <= last_controller
        ):
            raise ValueError("Expected increasing scheduled heartbeat grid")
        if epoch is None:
            epoch = (ident - index) % 1000000
        if ident != (epoch + index) % 1000000:
            raise ValueError("Heartbeat discontinuity or reboot")
        if abs(convert(controller) - at) + uncertainty >= Fraction(tick, 2):
            raise ValueError("Heartbeat assignment ambiguous")
        previous, last_controller = at, controller
        snapshots[at] = (ident, controller, published, state)
    return snapshots


def deliveries(path, completed, deadline, uncertainty):
    """Join by full immutable payload, never by closeness of arrival or value."""
    prev = -1
    newest = -1
    counts = Counter()
    for stamp, state in rows(path, ["received_ms", "state"]):
        now = milliseconds(stamp)
        if now < prev:
            raise ValueError("HA arrivals must be in capture order")
        prev = now
        if state in ("waiting", "off", "unavailable", "unknown"):
            counts["status_events"] += 1
            continue
        if state not in completed:
            raise ValueError("Unpaired or altered HA record")
        item, published, sample = completed[state]
        if now + uncertainty < published:
            raise ValueError("Arrival precedes publication")
        if "received_ms" in item:
            counts["duplicates"] += 1
            continue
        age = now - sample
        status = (
            "late"
            if age - uncertainty > deadline
            else "on_time"
            if age + uncertainty <= deadline
            else "uncertain"
        )
        reordered = item["at_ms"] < newest
        newest = max(newest, item["at_ms"])
        counts[status] += 1
        counts["out_of_order"] += int(reordered)
        item.update(
            received_ms=now,
            age_ms=float(age),
            transport_ms=float(now - published),
            delivery=status,
            out_of_order=reordered,
        )
    counts["missing"] = sum(
        "received_ms" not in item for item, _, _ in completed.values()
    )
    return dict(counts)


def segments(intervals, decisions):
    """Keep report offsets by sample time and count returns after explicit omissions."""
    grouped = [[] for _ in intervals]
    for item in decisions:
        grouped[item["segment"]].append(item)
    reports = []
    for (start, end, target, rival), group in zip(intervals, grouped, strict=True):
        result = dict(
            start_ms=start,
            end_ms=end,
            target_cpm=str(target) if target else None,
            rival_cpm=str(rival) if rival else None,
            expected=len(group),
            methods={},
        )
        for method in METHODS:
            counts = Counter()
            times = []
            returns = 0
            withheld = False
            for item in group:
                code = (
                    item["outcomes"][method] if "outcomes" in item else item["status"]
                )
                counts[code] += 1
                if code == "withheld":
                    withheld = True
                elif "outcomes" in item and code != "disabled":
                    if withheld:
                        returns += 1
                    withheld = False
                    times.append(item["sample_ms"] - start)
            result["methods"][method] = dict(
                counts=dict(counts),
                reports=len(times),
                last_report_offset_ms=times[-1] if times else None,
                reports_after_withholding=returns,
            )
        reports.append(result)
    return reports


def analyze(
    folder,
    *,
    first_ms,
    tick_ms,
    uncertainty_ms,
    max_drift_ppm,
    deadline_ms,
    rival_harmonics=False,
):
    limits = (first_ms, tick_ms, uncertainty_ms, max_drift_ppm, deadline_ms)
    if (
        any(type(x) is not int or x < 0 for x in limits)
        or not tick_ms
        or not deadline_ms
        or 2 * uncertainty_ms >= tick_ms
    ):
        raise ValueError("Invalid clock or grid limits")
    orders = [1, 2, 3, 4] if rival_harmonics else [1]
    intervals = reference(folder / "reference.csv")
    end = intervals[-1][1]
    if first_ms >= end or len(range(first_ms, end, tick_ms)) > 1000000:
        raise ValueError("Use a nonempty session shorter than one ID cycle")
    convert, quality = clock(folder / "sync.csv", uncertainty_ms, max_drift_ppm)
    snapshots = on_grid(
        folder / "ticks.csv", first_ms, tick_ms, end, convert, uncertainty_ms
    )
    decisions = []
    completed = {}
    config = None
    segment = 0
    last_sample = -1
    last_publication = -1
    for at in range(first_ms, end, tick_ms):
        while at >= intervals[segment][1]:
            segment += 1
        left, right, target, rival = intervals[segment]
        item = dict(at_ms=at, segment=segment, status="missing_heartbeat")
        decisions.append(item)
        if at not in snapshots:
            continue
        ident, controller, published, state = snapshots[at]
        if controller <= last_publication:
            raise ValueError("Previous record overlaps next heartbeat")
        item.update(id=ident, controller_ms=controller)
        if state in ("", "waiting", "off"):
            if published:
                raise ValueError("No publication time expected without a record")
            item["status"] = state or "missing_record"
            continue
        fields = state.split(",")
        settings, values = RECORDS["decode"](fields)
        if config is not None and config != settings:
            raise ValueError("Split sessions at configuration changes")
        config = settings
        sent = milliseconds(published)
        sample = Fraction(fields[2]) * 1000
        if sample.denominator != 1:
            raise ValueError("Record must have millisecond resolution")
        if int(fields[1]) != ident:
            if state not in completed or completed[state][0]["published_ms"] != sent:
                raise ValueError("Unknown or conflicting stale payload")
            item.update(status="stale", original_at_ms=completed[state][0]["at_ms"])
            continue
        if fields[0] == "v2" and (int(fields[21]), int(fields[22])) != (
            controller,
            sent,
        ):
            raise ValueError("Adaptive controller timestamps disagree")
        if not last_sample < sample <= controller <= sent < controller + tick_ms:
            raise ValueError("Nonmonotonic samples or impossible publication")
        last_sample = sample
        last_publication = sent
        measured = convert(sample)
        if abs(measured - at) + uncertainty_ms >= Fraction(tick_ms, 2):
            raise ValueError("Old sample under a new ID")
        if measured - uncertainty_ms < left or measured + uncertainty_ms >= right:
            raise ValueError("Sample crosses or straddles reference boundary")
        outcomes = {}
        for i, method in enumerate(METHODS):
            if not settings[1] & (1 << i):
                outcomes[method] = "disabled"
                continue
            value = (
                None
                if values[i] is None
                else Fraction(fields[RECORDS["RATE_FIELDS"][i]])
            )
            outcomes[method] = classify(value, target, rival, orders)
        item.update(
            status="complete",
            published_ms=sent,
            sample_ms=float(measured),
            end_controller_ms=int(sample),
            outcomes=outcomes,
            delivery="missing",
        )
        completed[state] = (item, convert(sent), measured)
    delivery = deliveries(
        folder / "arrivals.csv", completed, deadline_ms, uncertainty_ms
    )
    for item in decisions:
        if "received_ms" in item:
            item["arrived_after_segment"] = (
                item["received_ms"] >= intervals[item["segment"]][1]
            )
    totals = {
        m: dict(
            Counter(
                d["outcomes"][m] if "outcomes" in d else d["status"] for d in decisions
            )
        )
        for m in METHODS
    }
    return dict(
        clock=quality,
        first_ms=first_ms,
        tick_ms=tick_ms,
        deadline_ms=deadline_ms,
        rival_orders=orders,
        config=config,
        expected=len(decisions),
        completed=len(completed),
        delivery=delivery,
        totals=totals,
        segments=segments(intervals, decisions),
        decisions=decisions,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    for name in (
        "first-ms",
        "tick-ms",
        "uncertainty-ms",
        "max-drift-ppm",
        "deadline-ms",
    ):
        parser.add_argument("--" + name, type=milliseconds, required=True)
    parser.add_argument("--rival-harmonics", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(**vars(args)), indent=2, allow_nan=False))
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
