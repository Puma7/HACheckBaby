"""Compare host C++ and the R2 line estimator on identical native suffixes."""

import argparse
import csv
import os
import runpy
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R2 = runpy.run_path(str(HERE.parent / "adaptive/run.py"))
SOURCE = R2["SOURCE"]
BIASES = ("none", "neg_up", "pos_down")
TOLERANCE = 0.001  # cycles/min, not a sensor-accuracy claim


def cpp(rows, source=HERE / "replay.cpp"):
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / ("probe.exe" if os.name == "nt" else "probe")
        flags = ["-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2"]
        if os.name == "nt" and "clang" in Path(compiler).name:
            flags.append("-fuse-ld=lld")
        subprocess.run(
            [
                compiler,
                *flags,
                "-I",
                HERE.parents[2] / "esphome/tests",
                source,
                "-o",
                exe,
            ],
            check=True,
        )
        result = subprocess.run(
            [exe],
            input="\n".join(rows) + "\n",
            text=True,
            stdout=subprocess.PIPE,
            check=True,
        )
        return np.array([float(line) for line in result.stdout.splitlines()])


def run(seeds):
    samples = [
        R2["trace"](i, fs, scene, bias)
        for i in seeds
        for fs in (10, 25)
        for scene in R2["SCENES"]
        for bias in BIASES
    ]
    accepted = np.zeros(len(samples), dtype=bool)
    reference = np.full(len(samples), np.nan)
    port = reference.copy()
    rows = []
    for i, (s, row) in enumerate(zip(samples, SOURCE["native"](samples), strict=True)):
        n, rates = SOURCE["accepted_suffix"](s, row)
        if not n:
            continue
        accepted[i] = True
        t, x = s.time[-n:], s.x[-n:].astype(float)
        reference[i] = R2["estimate"](t, x, rates[0], rates[4])[
            R2["METHODS"].index("line")
        ]
        # Round-trip native double timestamps and binary32 phase exactly.
        rows.append(f"{n} {rates[0]:.17g}")
        rows.extend(f"{a:.17g} {b:.9g}" for a, b in zip(t, x, strict=True))
    values = cpp(rows)
    if len(values) != accepted.sum() or np.isinf(values).any():
        raise ValueError("Malformed C++ output")
    port[accepted] = values
    ref, got = np.isfinite(reference), np.isfinite(port)
    both = ref & got
    delta = abs(reference - port)
    if not (both.any() and (accepted & ~ref).any() and (~accepted).any()):
        raise ValueError(
            "Need shared estimates, withheld estimates and rejected windows"
        )
    scenes = np.array([s.scene for s in samples])
    rates_hz = np.array([s.fs for s in samples])
    if not np.array_equal(
        port[scenes == "steady"], port[scenes == "swapped"], equal_nan=True
    ):
        raise ValueError("Identical waveforms distinguished")
    summary = []
    for scene in R2["SCENES"]:
        for fs in (10, 25):
            mask = (scenes == scene) & (rates_hz == fs)
            summary.append(
                dict(
                    scene=scene,
                    fs=fs,
                    windows=int(mask.sum()),
                    native_accepted=int(accepted[mask].sum()),
                    python_reports=int(ref[mask].sum()),
                    cpp_reports=int(got[mask].sum()),
                    shared=int(both[mask].sum()),
                    report_mismatch=int((ref[mask] != got[mask]).sum()),
                    outside_tolerance=int((mask & both & (delta > TOLERANCE)).sum()),
                )
            )
    print(
        f"{len(samples)} windows, {accepted.sum()} accepted, {both.sum()} shared, "
        f"max |difference| {delta[both].max():.9g} cycles/min"
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = run([17600] if args.quick else range(17500, 17516))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=data[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    failures = [r for r in data if r["report_mismatch"] or r["outside_tolerance"]]
    if failures:
        raise SystemExit(f"Host parity failed: {failures}")
