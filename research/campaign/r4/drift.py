"""Exploratory baseline repair after transfer failed on a 0.18 Hz nuisance.

Freeze 25000–25031, 10/25 Hz. Each step and matched slip group must reach
80% on each background, no scene may lose >5 points vs R4. Do not recover
withheld outputs. A changing nuisance frequency challenges extrapolation.
"""

import argparse
import csv
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TRANSFER = runpy.run_path(str(HERE / "transfer.py"))
MAIN = TRANSFER["MAIN"]
SOURCE = MAIN["SOURCE"]


def detrend(t, x, prior):
    """Fit the slow part before the last 2 s. Never read test metadata."""
    t = t - t[-1]
    if -t[0] < 8 or not 19.8 <= prior <= 90:
        return x
    early = t < -2
    u = t[early]
    y = x[early]

    def fit(design):
        trans = design.transpose(0, 2, 1)
        coef = np.linalg.solve(trans @ design, trans @ y[:, None])
        return coef[:, :, 0], np.mean(((design @ coef)[:, :, 0] - y) ** 2, axis=1)

    rates = prior + np.arange(-32, 33) / 4
    a = np.pi / 30 * rates[:, None] * u
    primary = np.stack(
        [np.ones_like(a), np.broadcast_to(u, a.shape), np.sin(a), np.cos(a)], axis=-1
    )
    _, cost = fit(primary)
    best = cost.argmin()
    slow = np.arange(8, 29) * 0.01
    b = 2 * np.pi * slow[:, None] * u
    basis = np.concatenate(
        [
            np.broadcast_to(primary[best], (len(slow), len(u), 4)),
            np.stack([np.sin(b), np.cos(b)], axis=-1),
        ],
        axis=-1,
    )
    coef, loss = fit(basis)
    j = loss.argmin()
    sn, cs = coef[j, -2:]
    if loss[j] > 0.7 * cost[best] or not 0.02 <= np.hypot(sn, cs) <= 0.10:
        return x
    angle = 2 * np.pi * slow[j] * t
    return x - sn * np.sin(angle) - cs * np.cos(angle)


def cases(seed, fs):
    rng = np.random.default_rng(seed + 80000)
    t = np.arange(12 * fs + 1) / fs
    amplitude = rng.uniform(0.035, 0.065)
    f = rng.uniform(0.10, 0.25)
    start = rng.uniform(-np.pi, np.pi)
    slope = rng.choice([-1, 1]) * 0.012
    for s in TRANSFER["cases"](seed, fs):
        if not s.scene.startswith("linear_"):
            continue
        for kind, bend in (("linear", 0), ("slow", 0), ("chirp", slope)):
            phase = start + 2 * np.pi * (f * t + 0.5 * bend * (t - 6) ** 2)
            background = 0 if kind == "linear" else amplitude * np.sin(phase)
            yield SOURCE["Input"](
                seed,
                fs,
                s.scene.replace("linear", kind),
                s.time,
                (s.x + background).astype(np.float32),
                s.target,
            )


def run(seeds):
    samples = [s for seed in seeds for fs in (10, 25) for s in cases(seed, fs)]
    for s, line in zip(samples, SOURCE["native"](samples), strict=True):
        n, rates = SOURCE["accepted_suffix"](s, line)
        row = dict(
            scene=s.scene,
            fs=s.fs,
            seed=s.seed,
            native=int(n > 0),
            corrected=0,
            competition="-",
            slow="-",
        )
        if n:
            t, x = s.time[-n:], s.x[-n:].astype(float)
            prior, e = rates[0], rates[4]
            r2 = MAIN["R3"]["R2"]["estimate"](t, x, prior, e)[-1]
            step = MAIN["R3"]["piecewise"](t, x, prior, r2)
            before = MAIN["compete"](t, x, prior, step)
            if np.isfinite(before):
                adjusted = detrend(t, x, prior)
                row["corrected"] = int(adjusted is not x)
                after = MAIN["compete"](t, adjusted, prior, step)
                row["competition"] = MAIN["score"](before, s.target, np.nan)
                row["slow"] = MAIN["score"](after, s.target, np.nan)
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    rows = list(run([25100] if args.quick else range(25000, 25032)))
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
            sum(r["corrected"] for r in subset),
            [sum(r[m] == "H" for r in subset) for m in ("competition", "slow")],
        )
