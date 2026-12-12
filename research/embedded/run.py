"""Build the embedded estimators and replay 2,400 deterministic synthetic windows."""

import argparse
import csv
import io
import math
import os
import statistics
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADERS = HERE.parents[1] / "esphome" / "components" / "checkbaby_mr60bha2"
METHODS = "ABCDE"


def replay():
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / ("benchmark.exe" if os.name == "nt" else "benchmark")
        command = [compiler, "-O2", "-std=c++17", "-Wall", "-Wextra", "-Werror"]
        if os.name == "nt" and "clang" in Path(compiler).name:
            command.append("-fuse-ld=lld")
        subprocess.run(
            [*command, "-I", HEADERS, HERE / "benchmark.cpp", "-o", exe], check=True
        )
        job = subprocess.run([exe], check=True, stdout=subprocess.PIPE, text=True)
        return job.stdout


def summary(rows):
    shared = [r for r in rows if all(math.isfinite(r[k]) for k in METHODS)]
    if not shared:
        raise ValueError("No windows accepted by all methods")
    cost = int(max(r["slices"] for r in rows))
    print(f"{len(rows)} windows, {len(shared)} shared, up to {cost} slices")
    print("   reported   MAE centre  MAE end  P95 end  max end  shared MAE end  max d")
    for k in METHODS:
        valid = [r for r in rows if math.isfinite(r[k])]
        if not valid:
            raise ValueError(f"No {k} estimates")
        centre = statistics.mean(abs(r[k] - r["centre"]) for r in valid)
        errors = sorted(abs(r[k] - r["end"]) for r in valid)
        p95 = errors[math.ceil(0.95 * len(errors)) - 1]
        common = statistics.mean(abs(r[k] - r["end"]) for r in shared)
        delta = "-"
        if k in "CDE":
            diffs = [abs(r[k] - r["ref_" + k]) for r in valid]
            # Regression guard for the bounded search on this fixture only.
            if not all(d <= (0.15 if k == "E" else 0.02) for d in diffs):
                raise ValueError(f"Check embedded vs double reference on {k}")
            delta = f"{max(diffs):.5f}"
        print(
            f"{k}  {len(valid):8d} {centre:11.5f} {statistics.mean(errors):8.5f}"
            f" {p95:8.5f} {errors[-1]:8.5f} {common:15.5f} {delta:>10s}"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write results to a new CSV file")
    args = parser.parse_args()
    raw = replay()
    rows = []
    for record in csv.DictReader(io.StringIO(raw)):
        row = {
            k: v if k in ("scene", "status") else float(v) for k, v in record.items()
        }
        for k in METHODS:
            missing = row["status"] != "periodic"
            if math.isinf(row[k]) or (missing and not math.isnan(row[k])):
                raise ValueError(f"Invalid result for {k} on {record}")
        rows.append(row)
    if len(rows) != 2400:
        raise ValueError("Incomplete replay")
    for scene in ("clean", "jitter", "neighbor", "rising", "falling", "all"):
        print(scene, end="  ")
        summary([r for r in rows if scene == "all" or r["scene"] == scene])
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as output:
            output.write(raw)


if __name__ == "__main__":
    main()

