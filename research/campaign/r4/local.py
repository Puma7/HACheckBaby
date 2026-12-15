"""Exploratory R4 follow-up after late reports on loud stops.

Freeze seeds 24000–24031. Keep R3's frequency, test the last 1.1 s at
that rate, independently of early-fit availability. For each cadence and
each absent scene at most 5% of streams with any report from 1.2 s.
For every active scene keep >=90% of individual R3 hits at 1.2 s
(after restart use 3.2 s). Empty references are inconclusive. Include
a low-frequency noise control. No tuning on this set.
"""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MAIN = runpy.run_path(str(HERE / "run.py"))
SOURCE = MAIN["SOURCE"]
AGES = MAIN["AGES"]
SCENES = (
    "steady",
    "step",
    "weak4",
    "weak7",
    "weak10",
    "weak4_step",
    "weak7_step",
    "weak10_step",
    "stop",
    "impulse",
    "loud",
    "colored",
    "restart",
)


def local(t, x, candidate):
    if not math.isfinite(candidate):
        return math.nan
    relative = t - t[-1]
    use = relative >= -1.1
    u, y = relative[use], x[use]
    if len(u) < 8 or -u[0] < 0.95:
        return math.nan
    a = np.pi / 30 * candidate * u
    design = np.column_stack((np.ones_like(a), np.sin(a), np.cos(a)))
    coef, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    residual = np.mean((y - design @ coef) ** 2)
    if rank != 3 or np.hypot(*coef[1:]) < 0.035 or residual > 0.35 * np.var(y):
        return math.nan
    return candidate


def cases(seed, fs):
    """Reuse the matched stop, adding slow correlated noise in place of its tail."""
    for scene, stamp, x, truth, _ in MAIN["DATA"]["streams"](seed, fs):
        if scene not in SCENES:
            continue
        yield scene, stamp, x, truth
        if scene == "stop":
            rng = np.random.default_rng(seed + 50000)
            altered = x.copy()
            state = rng.normal()
            alpha = math.exp(-1 / (0.25 * fs))
            for i in range(12 * fs + 1, len(x)):
                state = alpha * state + math.sqrt(1 - alpha**2) * rng.normal()
                altered[i] += 0.06 * state
            yield "colored", stamp, altered, truth


def run(seeds):
    samples = [
        SOURCE["Input"](seed, fs, name, t, x, truth[-1])
        for seed in seeds
        for fs in (10, 25)
        for name, t, x, truth in cases(seed, fs)
    ]
    native = iter(
        SOURCE["native"](
            samples, checkpoints=lambda fs: (round(12.4 * fs) + 1, round(0.4 * fs))
        )
    )
    for s in samples:
        row = dict(
            scene=s.scene, fs=s.fs, seed=s.seed, piecewise="", competition="", local=""
        )
        for age in AGES:
            end = 1 + round((12 + age) * s.fs)
            n, rates = SOURCE["accepted_suffix"](s, next(native))
            step = competition = recent = math.nan
            if n:
                t, x = s.time[end - n : end], s.x[end - n : end].astype(float)
                prior, e = rates[0], rates[4]
                r2 = MAIN["R3"]["R2"]["estimate"](t, x, prior, e)[-1]
                step = MAIN["R3"]["piecewise"](t, x, prior, r2)
                competition = MAIN["compete"](t, x, prior, step)
                recent = local(t, x, step)
            truth = math.nan if s.scene == "restart" and age <= 2 else s.target
            for key, rate in (
                ("piecewise", step),
                ("competition", competition),
                ("local", recent),
            ):
                row[key] += MAIN["score"](rate, truth, math.nan)
        yield row
    if next(native, None) is not None:
        raise ValueError("Unexpected extra checkpoint")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    rows = list(run([24100] if args.quick else range(24000, 24032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for scene in SCENES:
        for fs in (10, 25):
            group = [r for r in rows if r["scene"] == scene and r["fs"] == fs]
            index = 7 if scene == "restart" else 2
            print(
                scene,
                fs,
                [
                    (
                        sum(r[m][index] == "H" for r in group),
                        sum("C" in r[m][2:] for r in group),
                    )
                    for m in ("piecewise", "competition", "local")
                ],
            )
