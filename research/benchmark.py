"""Paired, deterministic, offline tests of frequency estimators on synthetic data."""

from __future__ import annotations

import argparse
import csv
import os
from collections import defaultdict
from pathlib import Path

if __name__ == "__main__":
    # Tiny matrices. Avoid a thread pool for every fit on BLAS builds.
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"

import numpy as np

from estimators import METHODS, Tracker, estimate

SCENES = (
    "steady",
    "irregular",
    "step",
    "neighbor",
    "weak",
    "gap",
    "stopped",
    "colored_noise",
    "fast_tone",
    "alias",
    "impostor",
)
ENDPOINTS = range(12, 33, 2)


def trace(scene, fs, seed):
    """Time stamp, observed phase and injected target rate. No target is NaN."""
    if scene not in SCENES:
        raise ValueError(scene)
    rng = np.random.default_rng(seed)
    t = np.arange(32 * fs + 1, dtype=float) / fs
    # Matched across scenarios. Jitter affects receipt, not the physical motion.
    stamp = t + rng.uniform(-0.08, 0.08, len(t)) / fs
    stamp[:: 2 * fs] = t[:: 2 * fs]
    f0 = rng.uniform(0.52, 1.02)
    angle = rng.uniform(-np.pi, np.pi)
    noise = rng.normal(0, 0.022, len(t))
    rate = np.full_like(t, f0)
    amplitude = np.full_like(t, 0.32)
    if scene == "irregular":
        rate += 0.085 * np.sin(2 * np.pi * t / 17) + 0.037 * np.sin(2 * np.pi * t / 7)
    elif scene == "step":
        rate[t >= 16] += 0.16
    elif scene == "weak":
        amplitude[t >= 16] = 0.04

    # Integrate the instantaneous frequency. Do not introduce a phase jump at a rate change.
    phase = angle + 2 * np.pi * np.r_[0, np.cumsum(rate[:-1]) / fs]
    x = amplitude * np.sin(phase) + noise + 0.004 * t
    if scene == "neighbor":
        x += 0.14 * np.sin(2 * np.pi * (f0 + 0.101) * t + angle / 2)
    if scene == "gap":
        keep = (t < 15) | (t > 16)
        stamp, x = stamp[keep], x[keep]
    if scene == "stopped":
        x[t >= 16] = noise[t >= 16]
        rate[t >= 16] = np.nan
    if scene in ("colored_noise", "fast_tone", "alias", "impostor"):
        rate[:] = np.nan
        if scene == "colored_noise":
            x = np.convolve(noise * 5, 0.7 ** np.arange(20))[: len(t)]
        if scene == "fast_tone":
            x = 0.18 * np.sin(2 * np.pi * 2.15 * t) + noise
        if scene == "alias":
            x = 0.29 * np.sin(2 * np.pi * 9.5 * t) + noise
        # The impostor is deliberately bit-identical to steady, with different
        # provenance. No single-channel algorithm can distinguish those worlds.
    return stamp, x, rate


def observations(*, quick=False):
    """Never pass truth, scenario, future samples or seed into an estimator."""
    for scene in SCENES:
        for fs in (10, 20, 25):
            for seed in range(1 if quick else 8):
                t, x, rate = trace(scene, fs, seed)
                tracker = Tracker()
                for at in ENDPOINTS:
                    use = (t >= at - 12) & (t <= at)
                    current = rate[at * fs]
                    readings = estimate(t[use], x[use], at, tracker)
                    for method, observed in readings.items():
                        yield (scene, fs, seed, at, method, 60 * current, 60 * observed)


def summary(rows):
    groups = defaultdict(list)
    common = defaultdict(set)
    for scene, fs, seed, at, method, truth, value in rows:
        key = (scene, fs, seed, at)
        if np.isfinite(truth) and np.isfinite(value):
            common[key].add(method)
        groups[scene, method].append((truth, value, key))
        groups["ALL", method].append((truth, value, key))
    for (scene, method), records in groups.items():
        ref, got, _ = zip(*records)
        ref, got = np.asarray(ref), np.asarray(got)
        shared = [abs(a - b) for a, b, k in records if len(common[k]) == len(METHODS)]
        positive, reported = np.isfinite(ref), np.isfinite(got)
        used = positive & reported
        errors = abs(ref[used] - got[used])
        yield {
            "scene": scene,
            "method": method,
            "target_windows": int(positive.sum()),
            "reported": int(used.sum()),
            "coverage_pct": round(100 * used.sum() / positive.sum(), 2)
            if positive.any()
            else None,
            "mae": round(float(errors.mean()), 4) if len(errors) else None,
            "p95": round(float(np.quantile(errors, 0.95, method="inverted_cdf")), 4)
            if len(errors)
            else None,
            "shared_n": len(shared),
            "shared_mae": round(float(np.mean(shared)), 4) if shared else None,
            "absent_windows": int((~positive).sum()),
            "false_positive": int((~positive & reported).sum()),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick", action="store_true", help="one seed per case and sample rate"
    )
    parser.add_argument(
        "--out", type=Path, help="new directory for observations and grouped results"
    )
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    rows = list(observations(quick=args.quick))
    groups = list(summary(rows))
    if args.out:
        with (args.out / "windows.csv").open("w", newline="", encoding="utf-8") as file:
            csv_out = csv.writer(file)
            csv_out.writerow(
                [
                    "scene",
                    "fs",
                    "seed",
                    "end_s",
                    "method",
                    "truth_per_min",
                    "estimate_per_min",
                ]
            )
            csv_out.writerows(rows)
        with (args.out / "summary.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=groups[0].keys())
            writer.writeheader()
            writer.writerows(groups)
    print(
        f"NumPy {np.__version__}, {len(rows) // len(METHODS)} paired synthetic windows"
    )
    shared_count = next(g["shared_n"] for g in groups if g["scene"] == "ALL")
    print(f"Shared MAE uses {shared_count} windows accepted by every method")
    print(
        "method             coverage    MAE    P95   shared MAE    false positives / absent windows"
    )
    for group in groups:
        if group["scene"] == "ALL":
            numbers = {k: v if v is not None else np.nan for k, v in group.items()}
            print(
                "{method:18s} {coverage_pct:6.2f}%  {mae:5.2f}  {p95:5.2f}    {shared_mae:5.2f}       "
                "{false_positive:4d}/{absent_windows}".format(**numbers)
            )


if __name__ == "__main__":
    main()
