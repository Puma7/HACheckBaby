"""R4 falsification on new off-grid changes with two matched endpoints.

Seeds 23000–23031 at 10 and 25 Hz. No refit or threshold changes. For each
background require >=80% hits separately on the step and both slip controls,
and <=5 percentage points net loss vs R3 per scene. Keep gate failures.
"""

import argparse
import csv
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MAIN = runpy.run_path(str(HERE / "run.py"))
SOURCE = MAIN["SOURCE"]
SCENES = ("step", "same_phase", "same_rate", "steady")


def cases(seed, fs):
    """Match the step with one shift in phase and another in final rate."""
    rng = np.random.default_rng(seed)
    t = np.arange(12 * fs + 1) / fs
    rate = rng.uniform(36, 60)
    jump = rng.choice([-1, 1]) * rng.uniform(5, 12)
    start = rng.uniform(-np.pi, np.pi)
    age = rng.uniform(0.65, 1.55)
    gain = rng.uniform(0.25, 0.38)
    elapsed = np.maximum(0, t - (12 - age))
    after = elapsed > 0
    ramp = jump * elapsed
    slip = jump * age * after
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12
    noise = rng.normal(0, 0.016, len(t))
    drift = rng.uniform(-0.3, 0.3) + rng.uniform(-0.03, 0.03) * t
    nuisance = 0.045 * np.sin(2 * np.pi * 0.18 * t + rng.uniform(-np.pi, np.pi))
    for background in ("linear", "curved"):
        for scene in SCENES:
            base = rate + jump if scene == "same_rate" else rate
            delta = ramp if scene == "step" else 0 if scene == "steady" else slip
            a = start + np.pi / 30 * (base * t + delta)
            x = drift + gain * np.sin(a) + noise
            if background == "curved":
                x += nuisance
            target = rate + jump if scene == "step" else base
            yield SOURCE["Input"](
                seed, fs, background + "_" + scene, stamp, x.astype(np.float32), target
            )


def run(seeds):
    samples = [s for seed in seeds for fs in (10, 25) for s in cases(seed, fs)]
    for s, line in zip(samples, SOURCE["native"](samples), strict=True):
        n, rates = SOURCE["accepted_suffix"](s, line)
        row = dict(scene=s.scene, fs=s.fs, seed=s.seed, native=int(n > 0))
        values = [np.nan] * 4
        if n:
            t, x = s.time[-n:], s.x[-n:].astype(float)
            prior, e = rates[0], rates[4]
            r2 = MAIN["R3"]["R2"]["estimate"](t, x, prior, e)[-1]
            step = MAIN["R3"]["piecewise"](t, x, prior, r2)
            values = [e, r2, step, MAIN["compete"](t, x, prior, step)]
        for method, value in zip(MAIN["METHODS"], values, strict=True):
            row[method] = MAIN["score"](value, s.target, np.nan)
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    rows = list(run([23100] if args.quick else range(23000, 23032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for name in sorted({r["scene"] for r in rows}):
        subset = [r for r in rows if r["scene"] == name]
        print(
            name,
            len(subset),
            [sum(r[m] == "H" for r in subset) for m in MAIN["METHODS"]],
        )
