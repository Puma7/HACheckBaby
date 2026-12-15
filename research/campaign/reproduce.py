"""Replay the synthetic experiments in a fresh directory, preserving older results."""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
# Recorded aggregate and number of columns identifying each group.
SUITES = {
    "physics/run": ("results.csv", 13),
    "harmonics/run": ("aggregate.csv", 6),
    "transitions/run": ("results.csv", 1),
    "withdrawal/run": ("results.csv", 2),
    "timing/run": ("aggregate.csv", 5),
    "parameters/run": ("summary.csv", 6),
    "endpoint/run": ("results.csv", 3),
    "local_cycles/run": ("summary.csv", 3),
    "local_cycles/offset": ("offset.csv", 3),
    "adaptive/run": ("summary.csv", 3),
    "adaptive/weak": ("weak.csv", 2),
    "r3/run": ("summary.csv", 3),
    "r3/slip": ("slip.csv", 2),
    "r3/stops": ("stops.csv", 4),
    "faint/run": ("summary.csv", 2),
    "interference/run": ("summary.csv", 2),
    "interference/center": ("center.csv", 2),
    "c6/run": ("parity.csv", 2),
    "r4/run": ("streams.csv", 3),
    "r4/iq": ("iq.csv", 5),
    "r4/transfer": ("transfer.csv", 3),
    "r4/local": ("local.csv", 3),
    "r4/drift": ("drift.csv", 3),
    "r5/run": ("streams.csv", 3),
    "r5/restart": ("restart.csv", 3),
}
ERROR_METRICS = {"mae", "p95", "mae_A_common", "delta_mae", "shared_mae", "shared_ref_mae"}
# These columns are measured in cycles/min. Never relax counts or group membership.
ERROR_TOLERANCE = 0.001


def compare_values(names, expected, actual):
    """Keep enough detail to distinguish compiler rounding from changed decisions."""
    deltas = {}
    failures = []
    for key, row in actual.items():
        for col, before, after in zip(names, expected[key], row, strict=True):
            if before == after:
                continue
            if col in ERROR_METRICS and before and after:
                diff = abs(float(before) - float(after))
                if math.isfinite(diff):
                    deltas[col] = max(deltas.get(col, 0), round(diff, 10))
                    if diff <= ERROR_TOLERANCE + 1e-12:
                        continue
            failures.append((key, col, before, after))
    return deltas, failures


def digest(path):
    # Canonical line endings for checkouts that convert text on Windows.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def read(path, nkeys):
    with path.open(encoding="utf-8", newline="") as stream:
        table = csv.reader(stream, strict=True)
        columns = next(table)
        if len(set(columns)) != len(columns) or len(columns) <= nkeys:
            raise ValueError(f"{path} has invalid columns")
        rows = {}
        for row in table:
            key = tuple(row[:nkeys])
            if len(row) != len(columns) or key in rows:
                raise ValueError(f"{path} has malformed or duplicate group {key}")
            rows[key] = row[nkeys:]
    if not rows:
        raise ValueError(f"{path} is empty")
    return columns, rows


def replay(out, quick, exact):
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    version = subprocess.check_output([compiler, "--version"], text=True).splitlines()[
        0
    ]
    meta = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "compiler": version,
        "system": platform.system(),
        "quick": quick,
        "runs": {},
    }
    differences = []
    failures = []
    reference = json.loads((HERE / "reference.json").read_text(encoding="utf-8"))
    if reference["quick"] or reference["runs"].keys() != SUITES.keys():
        raise ValueError("Reference manifest does not describe the full suite")
    for suite, (filename, nkeys) in SUITES.items():
        name = suite.split("/")[0]
        dest = out / name / filename
        dest.parent.mkdir(exist_ok=True)
        baseline = HERE / name / filename
        cmd = [sys.executable, HERE / f"{suite}.py", "--out", dest]
        if quick:
            cmd.append("--quick")
        print(f"Running {suite}", flush=True)
        subprocess.run(cmd, check=True, env={**os.environ, "CXX": compiler})
        labels, original = read(baseline, nkeys)
        recorded = reference["runs"][suite]
        if recorded["rows"] != len(original) or recorded["sha256"] != digest(baseline):
            raise ValueError(f"Reference table differs from reference.json for {suite}")
        generated, current = read(dest, nkeys)
        if generated != labels or (not quick and current.keys() != original.keys()):
            raise ValueError(f"Different columns or experiment groups in {suite}")
        item = {"sha256": digest(dest), "rows": len(current)}
        if not quick:
            changed = sum(row != original[k] for k, row in current.items())
            item["reference_sha256"] = digest(baseline)
            item["different_rows"] = changed
            print(f"{suite} has {changed}/{len(current)} changed rows.")
            if item["sha256"] != item["reference_sha256"]:
                differences.append(suite)
                deltas, unexpected = compare_values(labels[nkeys:], original, current)
                item["max_abs_differences"] = deltas
                item["unexpected_cells"] = len(unexpected)
                print(f"{suite} maximum absolute differences {deltas}")
                if unexpected:
                    print(f"{suite} unexpected changes (first five) {unexpected[:5]}")
                    failures.append(suite)
        meta["runs"][suite] = item
    with (out / "manifest.json").open("x", encoding="utf-8") as file:
        json.dump(meta, file, ensure_ascii=False, indent=2)
        file.write("\n")
    if failures:
        raise SystemExit(f"Results outside reference tolerances for {failures}")
    if differences and exact:
        raise SystemExit(f"Reference differs for {differences}")
    print(
        f"{len(SUITES)} runs complete. Different files on full comparison: {differences if not quick else 'n/a'}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="smaller functional checks")
    mode.add_argument(
        "--exact", action="store_true", help="require the reference CSV hashes"
    )
    parser.add_argument("--out", type=Path, help="new directory for CSVs and metadata")
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        replay(args.out.resolve(), args.quick, args.exact)
    else:
        with tempfile.TemporaryDirectory() as work:
            replay(Path(work), args.quick, args.exact)


if __name__ == "__main__":
    main()
