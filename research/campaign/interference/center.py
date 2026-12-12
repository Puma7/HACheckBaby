"""Exploratory paired 110-degree I/Q correction with arc and noise controls."""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

STUDY = runpy.run_path(str(Path(__file__).with_name("run.py")))
R2 = STUDY["R2"]
BAND = STUDY["TOLERANCE"]
CPM = STUDY["TARGET"]
FIXED = 2 * np.exp(1j * np.deg2rad(110))
SWINGS = {"wide": 1.4, "short": 0.25, "still": 0.0}
NOISE = {"low": 0.006, "high": 0.06}


def phase(z):
    """Use one continuous phase input for the native and offline paths."""
    if not np.all(np.isfinite(z)) or np.any(abs(z) == 0):
        raise ValueError("Undefined phase")
    raw = np.angle(z)
    wraps = bool(np.any(abs(np.diff(raw)) > np.pi))
    x = np.unwrap(raw).astype(np.float32)
    if np.max(abs(np.diff(x))) >= np.pi:
        raise ValueError("Phase step ambiguous after conversion")
    return x, wraps


def pairs(seed, fs):
    """Yield matched raw and fitted records. True offsets only score the fit."""
    rng = np.random.default_rng(seed)
    t = np.arange(12 * fs + 1) / fs
    start = rng.uniform(-np.pi, np.pi)
    wave = np.sin(2 * np.pi * CPM * t / 60 + start)
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12
    i, q = rng.normal(size=(2, len(t)))
    for arc, swing in SWINGS.items():
        for level, sigma in NOISE.items():
            direct = np.exp(1j * swing * wave) + sigma * (i + 1j * q)
            baseline = STUDY["center"](direct)
            if baseline is None:
                raise ValueError("Rank-deficient noisy direct fit")
            for geometry, offset in (("direct", 0), ("static", FIXED)):
                z = direct + offset
                fitted = STUDY["center"](z)
                if fitted is None or not np.allclose(
                    fitted, baseline, atol=1e-9, rtol=0
                ):
                    raise ValueError("Circle fit lost translation invariance")
                error = abs(np.mean(z - fitted) - offset)
                group = f"{arc}_{level}_{geometry}"
                yield group, stamp, z, fitted, float(error), CPM if swing else math.nan


def score(group, target, rates, accepted, wraps, error):
    """Arrays carry record and preprocessing variant, then method for rates."""
    valid = np.isfinite(rates)
    if valid[~accepted].any():
        raise ValueError("Rate escaped the native gate")
    hits = abs(rates - target) <= BAND
    doubled = abs(rates - 2 * target) <= BAND
    for j, variant in enumerate(("raw", "centered")):
        for i, method in enumerate(("E", "adaptive")):
            out = valid[:, j, i]
            hit = hits[:, j, i]
            raw = valid[:, 0, i]
            base = hits[:, 0, i]
            twice = doubled[:, 0, i]
            yield dict(
                scene=f"{group}_{variant}",
                method=method,
                windows=len(out),
                native_rejected=int((~accepted[:, j]).sum()),
                method_withheld=int((accepted[:, j] & ~out).sum()),
                reported=int(out.sum()),
                hits=int(hit.sum()),
                doubled=int(doubled[:, j, i].sum()),
                other=int((out & ~hit & ~doubled[:, j, i]).sum()),
                control_reports=int(out.sum()) if math.isnan(target) else 0,
                gained_hits=int((hit & ~base).sum()),
                lost_hits=int((base & ~hit).sum()),
                added_reports=int((out & ~raw).sum()),
                removed_reports=int((raw & ~out).sum()),
                double_to_hit=int((twice & hit).sum()),
                double_to_withheld=int((twice & ~out).sum()),
                phase_wraps=int(wraps[:, j].sum()),
                center_error_gt_0_1=int((error > 0.1).sum()) if j else "",
            )


def run(seeds):
    inputs, groups, truth = [], {}, {}
    for seed in seeds:
        for fs in (10, 25):
            for name, stamp, z, fitted, err, target in pairs(seed, fs):
                start = len(inputs)
                flags = []
                for waveform in (z, fitted):
                    x, wrapped = phase(waveform)
                    flags.append(wrapped)
                    inputs.append(
                        R2["SOURCE"]["Input"](seed, fs, "", stamp, x, math.nan)
                    )
                groups.setdefault(name, []).append(([start, start + 1], flags, err))
                truth[name] = target

    values, accepted = R2["replay"](inputs)
    rates = values[:, [R2["METHODS"].index(m) for m in ("E", "adaptive")]]
    for group, records in groups.items():
        indices, wraps, error = map(np.asarray, zip(*records, strict=True))
        yield from score(
            group, truth[group], rates[indices], accepted[indices], wraps, error
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path, help="new comparison CSV")
    args = parser.parse_args()
    rows = list(run([16100] if args.quick else range(16000, 16024)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print("Scene / adaptive reports, hits, doubled, native rejections")
    for row in rows:
        if row["method"] == "adaptive":
            print(
                *(
                    row[k]
                    for k in ("scene", "reported", "hits", "doubled", "native_rejected")
                )
            )


if __name__ == "__main__":
    main()
