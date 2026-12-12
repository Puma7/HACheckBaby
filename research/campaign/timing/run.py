"""Compile and replay paired timing trials against the actual ESPHome adapter."""

import argparse
import csv
import io
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ESPHOME = HERE.parents[2] / "esphome"
COMPONENT = ESPHOME / "components" / "checkbaby_mr60bha2"


def replay(quick: bool) -> str:
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / ("timing.exe" if os.name == "nt" else "timing")
        command = [compiler, "-O2", "-std=c++17", "-Wall", "-Wextra", "-Werror"]
        if os.name == "nt" and "clang" in Path(compiler).name:
            command.append("-fuse-ld=lld")
        # Only the clock differs from the adapter integration test stubs.
        for directory in (HERE / "clock", ESPHOME / "tests" / "stubs", COMPONENT):
            command.extend(["-I", str(directory)])
        command.extend(
            [
                str(HERE / "timing.cpp"),
                str(COMPONENT / "checkbaby_mr60bha2.cpp"),
                "-o",
                str(exe),
            ]
        )
        subprocess.run(command, cwd=work, check=True)
        args = [str(exe), "--quick"] if quick else [str(exe)]
        return subprocess.check_output(args, cwd=work, text=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick", action="store_true", help="two test settings per schedule"
    )
    parser.add_argument("--out", type=Path, help="write aggregates to a new CSV")
    args = parser.parse_args()
    raw = replay(args.quick)
    rows = list(csv.DictReader(io.StringIO(raw)))
    if len(rows) != (26 if args.quick else 312):
        raise ValueError("Incomplete timing campaign")
    counts = (
        "passes",
        "live",
        "periodic",
        "started",
        "records",
        "missed",
        "cancelled",
        "pending",
    )
    totals = {key: sum(int(row[key]) for row in rows) for key in counts}
    print(f"{len(rows)} paired trials, live parity and record checks passed")
    print(" ".join(f"{key}={value}" for key, value in totals.items()))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as output:
            output.write(raw)


if __name__ == "__main__":
    main()
