"""Exploratory R3 follow-up after the 0/64 phase-slip counterexample.

Indices 18000–18023. Require >=80% hits on pure slips, lose <=5 percentage
points versus piecewise in EACH other target scene, and preserve coverage.
The same shifted origin must not be used to assign a physical source.
"""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R3 = runpy.run_path(str(HERE / "run.py"))
early_fit = runpy.run_path(str(HERE / "model.py"))["early_fit"]
SOURCE = R3["SOURCE"]
SCENES = ("slip", "rate", "both", "smooth_slip", "steady", "stop")
METHODS = (*R3["METHODS"], "offset_test")


def guard(t, x, prior, candidate):
    """Check a discrete angular displacement at unchanged frequency."""
    if not math.isfinite(candidate) or t[-1] - t[0] < 7:
        return candidate
    t = t - t[-1]
    early = (t >= -7) & (t < -2.6)
    fit = early_fit(t[early], x[early], prior)
    if fit is None:
        return candidate
    rate, (dc, slope, sn, cs) = fit
    u = t[t >= -2.6]
    y = x[t >= -2.6] - dc - slope * u
    # Compare every admissible split with a fixed, signed phase offset.
    # Prefix sums give the unchanged loss before, and shifted loss after it.
    angle = 2 * np.pi * rate / 60 * u
    shifted = angle + np.arange(-16, 17)[:, None] * 0.05
    errors = (y - sn * np.sin(shifted) - cs * np.cos(shifted)) ** 2
    prefix = np.cumsum(errors, axis=1)
    cost = prefix[16] + (prefix[:, [-1]] - prefix)
    cost[:, u > -0.35] = np.inf
    offset, split = np.unravel_index(cost.argmin(), cost.shape)
    best = cost[offset, split]
    # A finite phase shift can also approximate an actual frequency jump.
    # Compete directly with the continuous step family at the same early fit.
    elapsed = np.maximum(0, u + np.arange(15, 256, 10)[:, None] / 100)
    slopes = np.arange(-14, 15)[:, None, None] * (2 * np.pi / 60)
    ramp = angle + slopes * elapsed
    alternate = np.sum((y - sn * np.sin(ramp) - cs * np.cos(ramp)) ** 2, axis=2)
    if (
        abs(offset - 16) >= 3
        and best <= 0.4 * prefix[16, -1]
        and best < 0.80 * alternate.min()
        and best <= len(u) * 0.028**2
    ):
        return rate
    return candidate


def cases(seed, fs):
    """Unseen timing, coloured noise and a small harmonic in every scene."""
    rng = np.random.default_rng(seed)
    t = np.arange(12 * fs + 1) / fs
    rate = rng.uniform(36, 64)
    jump = rng.uniform(5, 12) * rng.choice([-1, 1])
    shift = rng.uniform(0.20, 0.70) * rng.choice([-1, 1])
    start = rng.uniform(-np.pi, np.pi)
    amplitude = rng.uniform(0.24, 0.40)
    bias = rng.uniform(-0.4, 0.4) + rng.uniform(-0.035, 0.035) * t
    ages = rng.uniform([0.35, 0.65, 1.05], [0.55, 0.95, 1.55])
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12
    noise = rng.normal(0, 0.016, len(t) + 1)
    background = bias + (noise[1:] + 0.5 * noise[:-1]) / math.sqrt(1.25)
    for scene in SCENES:
        # Keep the no-event baseline once. The other changes use paired times.
        for age in [0] if scene == "steady" else ages:
            elapsed = t - (12 - age)
            step = jump if scene in ("rate", "both") else 0
            phase = start + 2 * np.pi / 60 * (rate * t + step * np.maximum(0, elapsed))
            if scene in ("slip", "both"):
                phase += shift * (elapsed > 0)
            elif scene == "smooth_slip":
                phase += shift * np.clip(elapsed / 0.25, 0, 1)
            wave = amplitude * (np.sin(phase) + 0.06 * np.sin(2 * phase))
            target = rate + step
            if scene == "stop":
                wave[elapsed > 0] = 0
                target = math.nan
            x = (wave + background).astype(np.float32)
            yield SOURCE["Input"](seed, fs, scene, stamp, x, target)


def run(seeds):
    samples = [s for seed in seeds for fs in (10, 25) for s in cases(seed, fs)]
    values = np.full((len(samples), len(METHODS)), math.nan)
    accepted = np.zeros(len(samples), dtype=bool)
    for i, (s, row) in enumerate(zip(samples, SOURCE["native"](samples), strict=True)):
        n, rates = SOURCE["accepted_suffix"](s, row)
        if n:
            accepted[i] = True
            t, x = s.time[-n:], s.x[-n:].astype(float)
            e = rates[4]
            adaptive = R3["R2"]["estimate"](t, x, rates[0], e)[-1]
            step = R3["piecewise"](t, x, rates[0], adaptive)
            values[i] = e, adaptive, step, guard(t, x, rates[0], step)
    if not np.array_equal(np.isfinite(values[:, 2]), np.isfinite(values[:, 3])):
        raise ValueError("Changed coverage")
    names = np.array([s.scene for s in samples])
    truth = np.array([s.target for s in samples])
    for scene in SCENES:
        mask = names == scene
        hits = abs(values[mask] - truth[mask, None]) <= R3["BAND"]
        for i, method in enumerate(METHODS):
            valid = np.isfinite(values[mask, i])
            hit = hits[:, i]
            row = dict(
                scene=scene,
                method=method,
                windows=len(valid),
                native_rejected=int((~accepted[mask]).sum()),
                withheld_after_gate=int((accepted[mask] & ~valid).sum()),
                reported=int(valid.sum()),
                within2="",
                wrong="",
                gained_vs_step="",
                lost_vs_step="",
            )
            if scene != "stop":
                row.update(
                    within2=int(hit.sum()),
                    wrong=int((valid & ~hit).sum()),
                    gained_vs_step=int((hit & ~hits[:, 2]).sum()),
                    lost_vs_step=int((~hit & hits[:, 2]).sum()),
                )
            yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = list(run(range(18100, 18102) if args.quick else range(18000, 18024)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        print(*row.values())
