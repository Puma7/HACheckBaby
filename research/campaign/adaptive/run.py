"""Paired R2 test of baseline removal and local consensus on native suffixes."""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R1 = runpy.run_path(str(HERE.parent / "local_cycles/run.py"))
SOURCE = R1["SOURCE"]
SCENES = (*R1["SCENES"], "weak", "reflector", "stop_impulse")
BIASES = {
    "none": (0, 0),
    "pos_up": (0.35, 0.035),
    "pos_down": (0.35, -0.035),
    "neg_up": (-0.35, 0.035),
    "neg_down": (-0.35, -0.035),
}
METHODS = ("E", "recent_E", "line", "joint", "agree", "adaptive")


def trace(seed, fs, scene, bias):
    base = {"weak": "steady", "reflector": "steady", "stop_impulse": "pause"}
    s = R1["make"](seed, fs, base.get(scene, scene))
    s.scene = scene
    t = np.rint(s.time * fs) / fs
    x = s.x.astype(float)
    if scene == "weak":
        # Preserve the same noise realization when reducing only the oscillator.
        noise = R1["make"](seed, fs, "noise").x
        last = t > 10.8
        x[last] = noise[last] + 0.07 / 0.32 * (x[last] - noise[last])
    elif scene == "stop_impulse":
        x[np.argmin(abs(t - 11.5))] += 0.35
    elif scene == "reflector":
        # R1 clutter geometry. Subtract the static bearing to stay off the wrap.
        rng = np.random.default_rng(seed)
        s.target = 36.0
        phase = 0.8 * np.sin(2 * np.pi * 0.6 * t + rng.uniform(0, 2 * np.pi))
        fixed = 2 * np.exp(2j * np.pi / 3)
        x = np.angle((fixed + np.exp(1j * phase)) / (fixed + 1))
        x += rng.normal(0, 0.006, len(x))
    dc, slope = BIASES[bias]
    s.x = (x + dc + slope * t).astype(np.float32)
    if np.max(abs(s.x)) >= np.pi:
        raise ValueError("This experiment assumes unwrapped input")
    return s


def estimate(t, x, prior, e):
    """E is the native reference. Only observed values enter this function."""
    empty = (e,) + (math.nan,) * (len(METHODS) - 1)
    if (
        len(t) < 30
        or not 19.8 <= prior <= 90
        or not np.isfinite(t).all()
        or not np.isfinite(x).all()
        or t[-1] - t[0] < 5
        or np.any((np.diff(t) <= 0) | (np.diff(t) > 0.15))
    ):
        return empty
    t = t - t[-1]
    use = t >= -5
    u = t - t[use].mean()
    wave = 2 * np.pi * prior / 60 * u
    design = np.column_stack((np.ones_like(u), u, np.sin(wave), np.cos(wave)))
    linear = design[:, :2]
    # R1 line control fits the same interval without sinusoidal regressors.
    line = np.linalg.lstsq(linear[use], x[use], rcond=None)[0]
    z_line = R1["local"](t, x - linear @ line, prior)[0]
    coef, _, rank, _ = np.linalg.lstsq(design[use], x[use], rcond=None)
    if rank != 4:
        return e, math.nan, z_line, math.nan, math.nan, math.nan
    y = x - linear @ coef[:2]
    z, _, phase = R1["local"](t, y, prior)
    # Trim the tails to avoid treating one impulse as sustained variation.
    low, high = np.quantile(y[t >= -1], [0.1, 0.9])
    recent_e = agree = math.nan
    if high - low >= 0.10:
        recent_e = e
        if abs(z - phase) <= 3:
            candidate = (2 * z + phase) / 3
            # Same cycle support and upper-band separation required by E.
            f = candidate / 60
            if f * -t[0] >= 2.5 and (1.5 - f) * -t[0] >= 1:
                agree = candidate
    adaptive = agree if np.isfinite(agree) else recent_e
    return e, recent_e, z_line, z, agree, adaptive


def replay(samples):
    results = []
    accepted = []
    for s, row in zip(samples, SOURCE["native"](samples), strict=True):
        n, rates = SOURCE["accepted_suffix"](s, row)
        accepted.append(n > 0)
        if not n:
            results.append((math.nan,) * len(METHODS))
        else:
            results.append(
                estimate(s.time[-n:], s.x[-n:].astype(float), rates[0], rates[4])
            )
    return np.asarray(results), np.asarray(accepted)


def measure(split, group, seeds, truth, values, accepted):
    positive = np.isfinite(truth)
    if not len(truth) or (positive.any() and not positive.all()):
        raise ValueError("Keep targets and controls separate")
    errors = abs(values - truth[:, None])
    hits = errors <= 2 + 1e-5
    reported = np.isfinite(values)
    if np.any(reported[~accepted]):
        raise ValueError("Estimate escaped the native gate")
    # Resample entire seeds. All scenes, sample rates and biases stay paired.
    if group == "targets":
        by_seed = np.array(
            [hits[seeds == seed].mean(axis=0) for seed in np.unique(seeds)]
        )
        draw = np.random.default_rng(942).integers(
            len(by_seed), size=(4000, len(by_seed))
        )
        delta = (by_seed - by_seed[:, [0]]) * 100
        lower, upper = np.quantile(delta[draw].mean(axis=1), [0.025, 0.975], axis=0)
    for i, method in enumerate(METHODS):
        valid = reported[:, i]
        hit = hits[:, i]
        row = dict(
            split=split,
            group=group,
            method=method,
            windows=len(values),
            native_accepted=int(accepted.sum()),
            reported=int(valid.sum()),
            withheld=int((~valid).sum()),
            within2="",
            wrong="",
            gained_E="",
            lost_E="",
            gained_line="",
            lost_line="",
            mae="",
            p95="",
            net_pp_E="",
            lo95="",
            hi95="",
        )
        if positive.all():
            row.update(within2=int(hit.sum()), wrong=int((valid & ~hit).sum()))
            for ref in ("E", "line"):
                other = hits[:, METHODS.index(ref)]
                row["gained_" + ref] = int((hit & ~other).sum())
                row["lost_" + ref] = int((other & ~hit).sum())
            if valid.any():
                e = errors[valid, i]
                row.update(
                    mae=round(float(e.mean()), 4),
                    p95=round(float(np.quantile(e, 0.95, method="inverted_cdf")), 4),
                )
            if group == "targets":
                row.update(
                    net_pp_E=round(float(delta[:, i].mean()), 3),
                    lo95=round(float(lower[i]), 3),
                    hi95=round(float(upper[i]), 3),
                )
        yield row


def run(split, indices):
    inputs = [
        (trace(i, fs, scene, bias), bias)
        for i in indices
        for fs in (10, 25)
        for scene in SCENES
        for bias in BIASES
    ]
    samples, bias = zip(*inputs, strict=True)
    table, accepted = replay(samples)
    names = np.array([s.scene for s in samples])
    ids = np.array([s.seed for s in samples])
    truth = np.array([s.target for s in samples])
    sample_rates = np.array([s.fs for s in samples])
    if not np.array_equal(
        table[names == "steady"], table[names == "swapped"], equal_nan=True
    ):
        raise ValueError("Indistinguishable inputs produced different decisions")
    if np.isfinite(table[np.isin(names, ["gap", "noise"])]).any():
        raise ValueError("Unexpected output on gap or noise")
    targets = np.isfinite(truth)
    groups = {"targets": targets, "controls": ~targets}
    groups.update({scene: names == scene for scene in SCENES})
    groups.update({b: targets & (np.array(bias) == b) for b in BIASES})
    groups.update({f"{fs}Hz": targets & (sample_rates == fs) for fs in (10, 25)})
    for group, mask in groups.items():
        yield from measure(
            split, group, ids[mask], truth[mask], table[mask], accepted[mask]
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true")
    mode.add_argument("--dev-only", action="store_true")
    parser.add_argument("--out", type=Path, help="new summary CSV")
    args = parser.parse_args()
    if args.quick:
        rows = list(run("smoke", range(9200, 9202)))
    else:
        rows = list(run("dev", range(9100, 9108)))
        if not args.dev_only:
            rows.extend(run("eval", range(10000, 10032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        if row["group"] in ("targets", "controls"):
            print(*row.values())


if __name__ == "__main__":
    main()
