"""Offline-only audition of three motion-rate withdrawal rules."""

import argparse
from collections import Counter, defaultdict
import csv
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
CASES = (
    "stop", "stop_noise", "stop_tone", "stop_fast", "steady", "noise",
    "weak", "weak_noise", "drop", "faint", "change",
)
RULES = ("live", "floor", "short", "long")


def check(ok: bool, message: str) -> None:
    if not ok:
        raise AssertionError(message)


def replay(quick: bool) -> tuple[list[str], int]:
    grid = list(itertools.product(
        (13,) if quick else (9, 13, 22),
        (0.73,) if quick else (0.43, 0.73, 1.03),
        (0.23, 1.31, 2.44),
        (0.25, 0.75, 1.25, 1.75),
    ))
    commands = "".join(
        f"{case} {fs} {hz} {phase} {math.ceil(fs * lead)}\n"
        for case in CASES for fs, hz, phase, lead in grid
    )
    with tempfile.TemporaryDirectory() as temp:
        exe = Path(temp) / ("withdraw.exe" if os.name == "nt" else "withdraw")
        compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
        linker = ["-fuse-ld=lld"] if os.name == "nt" and "clang" in Path(compiler).name else []
        subprocess.run(
            [compiler, *linker, "-std=c++17", "-O2", "-ffp-contract=off",
             "-Wall", "-Wextra", "-Werror", "-I", str(INCLUDE), str(HERE / "withdraw.cpp"),
             "-o", str(exe)], cwd=temp, check=True,
        )
        result = subprocess.run(
            [str(exe)], input=commands, text=True, stdout=subprocess.PIPE, cwd=temp, check=True,
        )
    return result.stdout.splitlines(), len(grid)


def summary(quick: bool) -> str:
    lines, n = replay(quick)
    check(len(lines) == len(CASES) * n * 8, "missing evaluations")
    totals: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    last: dict[tuple[str, str], float] = {}
    for line in lines:
        case, seconds, match, *flags = line.split()
        held = case.startswith("stop")
        delay = float(seconds)
        check(case in CASES and 0 < delay < 16, line)
        for rule, value in zip(RULES, flags, strict=True):
            check(value in ("0", "1") and value <= flags[0], "added decision")
            key = (case, rule)
            counts = totals[key]
            counts["n"] += 1
            keep = value == "1"
            counts["P"] += keep
            counts["no_live_P"] += flags[0] == "0"
            counts["veto"] += flags[0] != value
            counts["correct"] += keep and not held and match == "1"
            counts["lost"] += flags[0] != value and not held and match == "1"
            counts["wrong_rate"] += keep and not held and match == "0"
            if held and keep:
                last[key] = max(delay, last.get(key, 0.0))
            if delay < 4:
                counts["early"] += keep
                counts["early_n"] += 1
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("case", "rule", "traces", "evaluations", "no_live_P", "veto", "P",
                     "P_lt4s", "evaluations_lt4s", "P_held", "last_P_held_s",
                     "moving_match", "moving_match_lost", "moving_outside_tolerance"))
    for case, rule in itertools.product(CASES, RULES):
        held = case.startswith("stop")
        c = totals[case, rule]
        check(c["n"] == n * 8 and c["early_n"] == n * 2, "unexpected denominator")
        check(c["P"] + c["no_live_P"] + c["veto"] == c["n"], "partition")
        if case == "steady":
            check(c["correct"] == c["n"], f"lost steady tone: {rule}")
        if case == "stop" and rule != "live":
            check(last.get((case, rule), 0) <= 1.25, f"late clean hold: {rule}")
        writer.writerow((case, rule, n, c["n"], c["no_live_P"], c["veto"], c["P"],
                         c["early"], c["early_n"], c["P"] if held else "",
                         last.get((case, rule), ""), "" if held else c["correct"],
                         "" if held else c["lost"], "" if held else c["wrong_rate"]))
    return stream.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path, help="directory or .csv file")
    args = parser.parse_args()
    result = summary(args.quick)
    if args.out:
        path = args.out
        if path.is_dir() or path.suffix.lower() != ".csv":
            path = path / "results.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="") as output:
            output.write(result)
    else:
        sys.stdout.write(result)


if __name__ == "__main__":
    main()
