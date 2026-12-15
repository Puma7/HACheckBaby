"""Blind conditional I/Q centering, with direct and drifting controls."""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R3 = runpy.run_path(str(HERE.parent / "interference/center.py"))
R2 = R3["R2"]
center = R3["STUDY"]["center"]
ANGLES = (105, 115, 125)
ARCS = {"still": 0, "short": 0.25, "medium": 0.8, "wide": 1.4}


def stable(z):
    """Use only received I/Q. A short arc cannot support a reliable correction."""
    if len(z) < 80 or not np.isfinite(z).all() or np.std(z) < 0.45:
        return False
    offsets = []
    for half in np.array_split(z, 2):
        fit = center(half)
        if fit is None or np.std(abs(fit)) > 0.09:
            return False
        offsets.append(np.mean(half - fit))
    return abs(offsets[0] - offsets[1]) <= 0.12 and abs(np.mean(offsets)) >= 0.25


def cases(seed, fs):
    rng = np.random.default_rng(seed)
    t = np.arange(12 * fs + 1) / fs
    rate = rng.uniform(31, 40)
    wave = np.sin(np.pi / 30 * rate * t + rng.uniform(-np.pi, np.pi))
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12
    i, q = rng.normal(size=(2, len(t)))
    geometry = {
        "direct": 0,
        **{str(angle): 2 * np.exp(1j * np.deg2rad(angle)) for angle in ANGLES},
        "drift": 2 * np.exp(1j * np.deg2rad(105 + 20 * t / 12)),
    }
    for arc, amplitude in ARCS.items():
        for sigma in (0.008, 0.055):
            direct = np.exp(1j * amplitude * wave) + sigma * (i + 1j * q)
            for name, offset in geometry.items():
                yield (
                    (arc, sigma, name),
                    stamp,
                    direct + offset,
                    rate if amplitude else math.nan,
                )


def run(seeds):
    inputs, groups = [], {}
    for seed in seeds:
        for fs in (10, 25):
            for key, stamp, z, target in cases(seed, fs):
                corrected = center(z)
                if corrected is None:
                    raise ValueError("Singular synthetic fit")
                groups.setdefault(key, []).append((len(inputs), stable(z), target))
                for signal in (z, corrected):
                    x, _ = R3["phase"](signal)
                    inputs.append(
                        R2["SOURCE"]["Input"](seed, fs, "", stamp, x, math.nan)
                    )
    values, accepted = R2["replay"](inputs)
    for (arc, sigma, geometry), group in groups.items():
        indices, apply, truth = map(np.asarray, zip(*group, strict=True))
        for method in ("E", "adaptive"):
            raw = values[indices, R2["METHODS"].index(method)]
            double = abs(raw - 2 * truth) <= R3["BAND"]
            original = abs(raw - truth) <= R3["BAND"]
            for variant, choose in (
                ("raw", np.zeros_like(apply)),
                ("always", np.ones_like(apply)),
                ("conditional", apply),
            ):
                sel = indices + choose
                out = values[sel, R2["METHODS"].index(method)]
                hit = abs(out - truth) <= R3["BAND"]
                valid = np.isfinite(out)
                yield dict(
                    arc=arc,
                    sigma=sigma,
                    geometry=geometry,
                    method=method,
                    variant=variant,
                    windows=len(sel),
                    centered=int(choose.sum()),
                    native_rejected=int((~accepted[sel]).sum()),
                    withheld=int((accepted[sel] & ~valid).sum()),
                    reported=int(valid.sum()),
                    hits=int(hit.sum()),
                    doubled=int((abs(out - 2 * truth) <= R3["BAND"]).sum()),
                    rescued=int((double & hit).sum()),
                    double_suppressed=int((double & ~valid).sum()),
                    gained=int((hit & ~original).sum()),
                    lost=int((~hit & original).sum()),
                    new_reports=int((valid & ~np.isfinite(raw)).sum()),
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    rows = list(run([22100] if args.quick else range(22000, 22024)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        if row["method"] == "adaptive" and row["variant"] == "conditional":
            print(*row.values())
