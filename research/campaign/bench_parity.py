"""Check the actual R4 adapter against the offline chain on independent seeds."""

import argparse
import math
import runpy
from collections import Counter
from pathlib import Path

import numpy as np

R5 = runpy.run_path(str(Path(__file__).parent / "r5/run.py"))
R4 = R5["R4"]
R3 = R4["R3"]


def cases(seed, fs):
    for name, _, x in labelled_cases(seed, fs):
        yield name, x


def labelled_cases(seed, fs):
    """Reference trajectories for scoring only, never sent to the adapter."""
    yield from R5["cases"](seed, fs)
    rng = np.random.default_rng(seed)
    t = np.arange(1000 // fs, 26501, 1000 // fs) / 1000
    event = rng.uniform(14.3, 15.7)
    elapsed = np.maximum(0, t - event)
    rate = rng.uniform(36, 54)
    angle = np.pi / 30 * rate * t + rng.uniform(-np.pi, np.pi)
    noise = rng.normal(0, 0.012, len(t))
    for name, offset in (
        ("slip", 0.9 * (elapsed > 0)),
        ("ramp", -0.8 * np.minimum(1, elapsed / 0.3)),
        ("mixed", 0.5 * (elapsed > 0) - 8 * np.pi / 30 * elapsed),
    ):
        a = angle + offset
        # Displacement is a disturbance, not a change of drive frequency.
        after = rate - 8 if name == "mixed" else rate
        ref = [(0, event * 1000, rate, None), (event * 1000, 26501, after, None)]
        yield (
            name,
            ref,
            (0.32 * np.sin(a) + 0.04 * np.cos(2 * a) + 0.01 * t + noise).astype(
                np.float32
            ),
        )


def compare(seeds):
    trials = [
        (seed, fs, name, x)
        for seed in seeds
        for fs in (10, 25)
        for name, x in cases(seed, fs)
    ]
    inputs = [(fs, x) for _, fs, _, x in trials]
    counts = Counter()
    maxima = [0.0, 0.0]
    differences = []
    for trial, original, port in zip(
        trials, R5["adapter"](inputs), R5["adapter"](inputs, adaptive=True), strict=True
    ):
        seed, fs, name, x = trial
        for base, new in zip(original[-7:], port[-7:], strict=True):
            at, ident, _, state = new
            context = (seed, fs, name, at)
            counts["ticks"] += 1
            if state == "waiting" and base[3] == "waiting":
                counts["waiting"] += 1
                continue
            fields = state.split(",")
            config, rates = R5["decode"](fields)
            v1 = base[3].split(",")
            if (
                int(fields[21]) != at
                or int(fields[22]) != new[2]
                or config != ("I", 113, 12, 0.02, 0.5)
                or int(fields[1]) != ident
                or float(fields[2]) * 1000 != at
                or any(fields[i] != v1[i] for i in (1, 2, 3, 5, 6, 7, 8, 9, 10, 14, 17))
            ):
                raise ValueError(f"Unpaired preset {context}")
            counts["paired"] += 1
            n = int(fields[8])
            end = at * fs // 1000
            t = np.arange(1 - n, 1) / fs
            y = x[end - n : end].astype(float)
            prior = rates[0]
            e = math.nan if rates[4] is None else rates[4]
            r2 = R3["R2"]["estimate"](t, y, prior, e)[-1]
            step = R3["piecewise"](t, y, prior, r2)
            r4 = R4["compete"](t, y, prior, step)
            for i, expected in enumerate((r2, r4)):
                method = ("R2", "R4")[i]
                actual = rates[5 + i]
                if actual is not None:
                    counts[method] += 1
                if math.isfinite(expected) and actual is not None:
                    error = abs(expected - actual)
                    maxima[i] = max(maxima[i], error)
                    if error <= 0.002:
                        continue
                elif actual is None and math.isnan(expected):
                    continue
                differences.append((*context, method, float(expected), actual))
    print(len(trials), "streams", dict(counts), "max errors", maxima)
    if differences or min(counts[k] for k in ("R2", "R4", "waiting")) == 0:
        raise ValueError(
            f"{len(differences)} deviations or missing coverage: {differences[:12]}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    compare(range(31000, 31002 if args.quick else 31032))
