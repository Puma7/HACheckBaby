"""Exploratory paired stop-time sweep after R3's variable-stop failure.

Freeze before evaluating seeds 19000-19031. Require at most 5% reports on
each stopped condition at each age >= 0.6 s, separately at 10 and 25 Hz.
Retain at least 90% of piecewise hits in each active scene at each age
and cadence. An empty reference is inconclusive. Keep earlier ages visible.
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
AGES = (0.4, 0.6, 0.8, 1.0, 1.2)
ABSENT = ("stop", "impulse", "loud")
ACTIVE = ("weak", "step", "steady")
METHODS = (*R3["METHODS"], "floor")


def floor(t, x, prior, candidate):
    """Withhold if only a quiet extrapolated baseline remains after trimming."""
    if not math.isfinite(candidate) or t[-1] - t[0] < 7:
        return candidate
    u = t - t[-1]
    early = (u >= -7) & (u < -2.6)
    fit = early_fit(u[early], x[early], prior)
    if fit is None:
        return candidate
    dc, slope = fit[1][:2]
    recent = u >= -0.4
    power = (x[recent] - dc - slope * u[recent]) ** 2
    if len(power) < 4:
        return candidate
    rms2 = np.sort(power)[:-1].mean()
    return math.nan if rms2 <= 0.032**2 else candidate


def cases(seed, fs):
    """Only intervention and its time vary within a block."""
    rng = np.random.default_rng(seed)
    t = np.arange(12 * fs + 1) / fs
    rate = rng.uniform(36, 64)
    jump = rng.uniform(5, 12) * rng.choice([-1, 1])
    phase = rng.uniform(-np.pi, np.pi) + 2 * np.pi * rate / 60 * t
    amplitude = rng.uniform(0.24, 0.40)
    bias = rng.uniform(-0.4, 0.4) + rng.uniform(-0.035, 0.035) * t
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12
    noise = rng.normal(size=len(t) + 1)
    z = (noise[1:] + 0.5 * noise[:-1]) / math.sqrt(1.25)
    for age in AGES:
        elapsed = np.maximum(0, t - (12 - age))
        after = elapsed > 0
        for scene in ABSENT + ACTIVE:
            angle = phase
            if scene == "step":
                angle = phase + 2 * np.pi * jump / 60 * elapsed
            wave = amplitude * (np.sin(angle) + 0.06 * np.sin(2 * angle))
            sigma = np.full(len(t), 0.016)
            target = rate + jump if scene == "step" else rate
            if scene in ABSENT:
                wave[after] = 0
                target = math.nan
                if scene == "loud":
                    sigma[after] = 0.06
                if scene == "impulse":
                    wave[-1 - round(0.2 * fs)] = 0.35
            elif scene == "weak":
                wave[after] *= 0.07 / amplitude
            x = (bias + wave + sigma * z).astype(np.float32)
            yield age, SOURCE["Input"](seed, fs, scene, stamp, x, target)


def run(seeds):
    blocks = [
        pair for seed in seeds for fs in (10, 25) for pair in cases(seed, fs)
    ]
    ages, samples = zip(*blocks, strict=True)
    values = np.full((len(samples), len(METHODS)), math.nan)
    accepted = np.zeros(len(samples), dtype=bool)
    for i, (s, row) in enumerate(zip(samples, SOURCE["native"](samples), strict=True)):
        n, rates = SOURCE["accepted_suffix"](s, row)
        if n:
            accepted[i] = True
            t, x = s.time[-n:], s.x[-n:].astype(float)
            e = rates[4]
            r2 = R3["R2"]["estimate"](t, x, rates[0], e)[-1]
            step = R3["piecewise"](t, x, rates[0], r2)
            values[i] = e, r2, step, floor(t, x, rates[0], step)
    keep = np.isfinite(values[:, -1])
    if not np.array_equal(values[keep, -1], values[keep, -2]):
        raise ValueError("Floor changed a reported value")
    if not np.array_equal(np.isfinite(values[:, 1]), np.isfinite(values[:, 2])):
        raise ValueError("Step changed R2 coverage")
    truth = np.array([s.target for s in samples])
    names = np.array([s.scene for s in samples])
    cadence = np.array([s.fs for s in samples])
    for scene in ABSENT + ACTIVE:
        for age in AGES:
            for fs in (10, 25):
                mask = (names == scene) & (np.asarray(ages) == age) & (cadence == fs)
                valid = np.isfinite(values[mask])
                hits = abs(values[mask] - truth[mask, None]) <= R3["BAND"]
                for i, method in enumerate(METHODS):
                    yield dict(
                        scene=scene,
                        age=age,
                        fs=fs,
                        method=method,
                        windows=int(mask.sum()),
                        native_rejected=int((~accepted[mask]).sum()),
                        reported=int(valid[:, i].sum()),
                        within2=int(hits[:, i].sum()) if scene in ACTIVE else "",
                        lost_vs_step=int((hits[:, 2] & ~hits[:, i]).sum())
                        if scene in ACTIVE
                        else "",
                    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = list(run(range(19100, 19102) if args.quick else range(19000, 19032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        if row["method"] == "floor":
            print(*row.values())
