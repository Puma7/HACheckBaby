"""Replay synthetic transitions through the C++ firmware processor, offline."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import io
import itertools
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
INCLUDE = HERE.parents[2] / "esphome/components/checkbaby_mr60bha2"

# Target amplitude after the event or recovery, in radians. A departing
# target leaves an oscillating input but no valid range, so has separate truth.
CASES = {
    "steady": 0.60, "held": 0.0, "onset": 0.60, "restart": 0.60,
    "tiny": 0.000005, "weak001": 0.001, "weak04": 0.04, "weak06": 0.06,
    "edge079": 0.079, "edge081": 0.081, "edge090": 0.09,
    "in_band": 0.0, "out_band": 0.0, "leave": 0.60, "gross": 0.60,
    "rollback": 0.60, "phase_gap": 0.60, "uart_gap": 0.60, "position_gap": 0.0,
}
GAPS = {"phase_gap": 2, "uart_gap": 12, "position_gap": 10.5}


@dataclass(frozen=True)
class Trace:
    case: str
    fs: int
    hz: float
    phase: int
    offset: int

    @property
    def gap(self) -> int:
        return math.ceil(self.fs * GAPS.get(self.case, 0))

    def command(self) -> str:
        return (
            f"{self.case} {CASES[self.case]} {self.fs} {self.hz} "
            f"{self.phase} {self.offset} {self.gap}\n"
        )

    def label(self) -> str:
        return f"{self.fs}/{self.hz}/{self.phase}/{self.offset}"


def grid(quick: bool) -> list[Trace]:
    rates = (10, 25) if quick else (8, 10, 20, 25)
    tones = (0.7,) if quick else (0.4, 0.7, 1.1)
    phases = (0, 2) if quick else range(4)
    return [
        Trace(case, fs, hz, phase, offset)
        for case, fs, hz, phase in itertools.product(CASES, rates, tones, phases)
        for offset in ((1, 2 * fs) if quick else (1, fs, 2 * fs))
    ]


def replay(traces: list[Trace]) -> list[str]:
    with tempfile.TemporaryDirectory() as temp:
        exe = Path(temp) / ("replay.exe" if os.name == "nt" else "replay")
        compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
        linker = ["-fuse-ld=lld"] if os.name == "nt" and "clang" in Path(compiler).name else []
        subprocess.run(
            [
                compiler, *linker,
                "-std=c++17", "-O2", "-ffp-contract=off", "-Wall", "-Wextra", "-Werror",
                "-I", str(INCLUDE), str(HERE / "replay.cpp"), "-o", str(exe),
            ],
            check=True,
            cwd=temp,
        )
        result = subprocess.run(
            [str(exe)],
            input="".join(trace.command() for trace in traces),
            text=True,
            stdout=subprocess.PIPE,
            check=True,
            cwd=temp,
        )
        return result.stdout.splitlines()


def check(ok: bool, message: str) -> None:
    if not ok:
        raise AssertionError(message)


@dataclass(frozen=True)
class Segment:
    trace: Trace
    previous: str
    decisions: list[tuple[float, str]]


def split(trace: Trace, series: str) -> list[tuple[str, Segment]]:
    fs = trace.fs
    ticks = range(2 * fs - trace.offset, trace.gap + 16 * fs, 2 * fs)
    check(len(series) == 1 + len(ticks), f"incomplete output: {trace} {series}")
    gap = []
    after = []
    for tick, state in zip(ticks, series[1:], strict=True):
        if tick < trace.gap:
            gap.append((tick / fs, state))
            limit = 10 if trace.case == "position_gap" else 0.3
            if (tick + 1) / fs > limit + 1e-8:
                check(state == "U", f"expired data: {trace} {tick} {series}")
        else:
            after.append(((tick - trace.gap) / fs, state))
    check(len(after) == 8, f"wrong follow-up: {trace}")
    name = trace.case
    for delay, state in after:
        if name in ("leave", "position_gap"):
            check(state == "U", f"borrowed evidence: {trace} {delay} {series}")
        if name in ("phase_gap", "uart_gap", "rollback") and delay < 5:
            check(state == "U", f"missing reacquisition: {trace} {delay} {series}")
        if name == "gross" and delay <= 4:
            check(state == "G", f"motion not suppressed: {trace} {delay} {series}")
        if name in ("weak001", "weak04", "weak06") and delay >= 4:
            check(state == "U", f"weak movement classified: {trace} {delay} {series}")
        if name == "held" and delay >= 4:
            check(state != "P", f"held target still periodic: {trace} {delay} {series}")
    if not gap:
        return [(name, Segment(trace, series[0], after))]
    return [
        (name + "_during", Segment(trace, series[0], gap)),
        (name + "_after", Segment(trace, gap[-1][1], after)),
    ]


def quantile(values: list[float], q: float) -> float | str:
    return sorted(values)[math.ceil(len(values) * q) - 1] if values else ""


def summarize(name: str, parts: list[Segment]) -> dict[str, int | float | str]:
    case = parts[0].trace.case
    during = name.endswith("_during")
    stopped = not during and CASES[case] == 0
    truth = "absent" if case == "leave" else "held" if stopped else "moving"
    expected = ""
    if not during and case == "held":
        expected = "N"
    if not during and truth == "moving" and CASES[case] >= 0.08:
        expected = "P"
    totals: Counter[str] = Counter()
    early: list[float] = []
    sustained: list[float] = []
    last: list[tuple[float, str]] = []
    late_windows = 0
    late_total = 0
    boundary_hits = 0
    boundary_total = 0
    missing_example = ""
    for part in parts:
        totals.update(state for _, state in part.decisions)
        boundary_total += part.decisions[0][0] == 0
        late_total += sum(delay >= 4 for delay, _ in part.decisions)
        if expected:
            found = [delay for delay, state in part.decisions if state == expected]
            if found:
                early.append(found[0])
            elif not missing_example:
                missing_example = part.trace.label()
            # A brief return of a stale peak need not indicate stable recovery.
            tail = []
            for delay, state in reversed(part.decisions):
                if state != expected:
                    break
                tail.append(delay)
            if len(tail) >= 2:
                sustained.append(tail[-1])
        wrong = "P" if stopped else "N" if truth == "moving" else ""
        errors = [delay for delay, state in part.decisions if state == wrong]
        boundary_hits += 0 in errors
        if errors:
            last.append((errors[-1], part.trace.label()))
        late_windows += sum(delay >= 4 for delay in errors)
    worst = max(last, default=("", ""), key=lambda item: item[0])
    return {
        "segment": name, "truth": truth, "traces": len(parts),
        "prior_P": sum(part.previous == "P" for part in parts),
        "prior_N": sum(part.previous == "N" for part in parts),
        "evaluations": totals.total(),
        **{key: totals[key] for key in "PNUGE"},
        "P_held": totals["P"] if stopped else "",
        "N_moving": totals["N"] if truth == "moving" else "",
        "wrong_traces": len(last), "evaluations_at0": boundary_total,
        "wrong_at0": boundary_hits, "evaluations_ge4s": late_total,
        "wrong_ge4s": late_windows, "last_wrong_s": worst[0],
        "example_fs_hz_phase_offset": worst[1], "goal": expected,
        "goal_missing": len(parts) - len(early) if expected else "",
        "missing_fs_hz_phase_offset": missing_example,
        "first_p50_s": quantile(early, 0.50), "first_p95_s": quantile(early, 0.95),
        "first_max_s": quantile(early, 1),
        "tail_missing": len(parts) - len(sustained) if expected else "",
        "tail_p50_s": quantile(sustained, 0.50), "tail_p95_s": quantile(sustained, 0.95),
        "tail_max_s": quantile(sustained, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="reduced grid, same cases")
    parser.add_argument("--out", type=Path, help="directory or .csv file")
    args = parser.parse_args()
    traces = grid(args.quick)
    groups: dict[str, list[Segment]] = defaultdict(list)
    for trace, series in zip(traces, replay(traces), strict=True):
        for name, part in split(trace, series):
            groups[name].append(part)
    rows = [summarize(name, parts) for name, parts in groups.items()]
    control = rows[0]
    check(control["P"] == control["evaluations"], f"steady control failed: {control}")
    check(len(groups) == len(CASES) + len(GAPS), "missing segment")
    result = io.StringIO()
    writer = csv.DictWriter(result, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if args.out:
        path = args.out
        if path.is_dir() or path.suffix.lower() != ".csv":
            path = path / "results.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="") as output:
            output.write(result.getvalue())
    else:
        sys.stdout.write(result.getvalue())


if __name__ == "__main__":
    main()
