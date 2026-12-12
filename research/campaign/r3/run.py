"""An independent R2 replication and a blinded, paired change-point challenge."""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R2 = runpy.run_path(str(HERE.parent / "adaptive/run.py"))
SOURCE = R2["SOURCE"]
piecewise = runpy.run_path(str(HERE / "model.py"))["piecewise"]
AGES = (0.2, 0.4, 0.6, 0.8, 1.2, 1.6, 2.4)
METHODS = ("E", "adaptive", "piecewise")
CONTROLS = ("gain", "slip", "gradual", "stop")
BAND = 2.0 + 1e-5


def changes(seed, fs):
    """Reuse the noise, timestamp jitter and starting phase within each block."""
    rng = np.random.default_rng(seed)
    t = np.arange(12 * fs + 1) / fs
    start = rng.uniform(36, 64)
    jump = rng.uniform(5, 12)
    phase = rng.uniform(-np.pi, np.pi) + 2 * np.pi * start * t / 60
    bias = rng.uniform(-0.4, 0.4) + rng.uniform(-0.035, 0.035) * t
    noise = rng.normal(0, 0.016, len(t))
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12

    def sample(scene, target, delta, gain=0.32):
        x = bias + noise + gain * np.sin(phase + delta)
        return SOURCE["Input"](seed, fs, scene, stamp, x.astype(np.float32), target)

    for age in AGES:
        for step in (jump, -jump):
            delta = 2 * np.pi / 60 * step * np.maximum(0, t - (12 - age))
            yield sample(f"age_{age}", start + step, delta)
    yield sample("gain", start, 0, np.where(t > 11.2, 0.16, 0.32))
    yield sample("slip", start, np.where(t > 11.2, 0.45, 0.0))
    # Frequency rises continuously for 0.7 s, followed by 0.2 s at the new rate.
    integral = (np.maximum(0, t - 11.1) ** 2 - np.maximum(0, t - 11.8) ** 2) / 1.4
    yield sample("gradual", start + jump, 2 * np.pi * jump / 60 * integral)
    yield sample("stop", math.nan, 0, np.where(t > 10.8, 0.0, 0.32))


def replay(samples):
    values = np.full((len(samples), len(METHODS)), np.nan)
    accepted = np.zeros(len(samples), dtype=bool)
    for i, (s, row) in enumerate(zip(samples, SOURCE["native"](samples), strict=True)):
        n, rates = SOURCE["accepted_suffix"](s, row)
        if not n:
            continue
        accepted[i] = True
        t, x = s.time[-n:], s.x[-n:].astype(float)
        e = rates[4]
        r2 = R2["estimate"](t, x, rates[0], e)[-1]
        values[i] = e, r2, piecewise(t, x, rates[0], r2)
    if not np.array_equal(np.isfinite(values[:, 1]), np.isfinite(values[:, 2])):
        raise ValueError("The step model must preserve R2 coverage")
    return values, accepted


def interval(ids, delta):
    """Seed-paired confidence limits in percentage points with equal block sizes."""
    keys, counts = np.unique(ids, return_counts=True)
    if not np.all(counts == counts[0]):
        raise ValueError("Unbalanced seed blocks")
    net = np.array([delta[ids == k].sum() for k in keys])
    draws = np.random.default_rng(1347).integers(len(keys), size=(4000, len(keys)))
    limits = np.quantile(net[draws].sum(axis=1), [0.025, 0.975], method="inverted_cdf")
    return [round(100 * int(count) / len(ids), 3) for count in limits]


def measure(series, group, ids, truth, values, accepted):
    target = np.isfinite(truth)
    if not len(truth) or (target.any() and not target.all()):
        raise ValueError("Mixed or empty group")
    if np.isfinite(values[~accepted]).any():
        raise ValueError("Report outside native gate")
    errors = abs(values - truth[:, None])
    hits = errors <= BAND
    for i, method in enumerate(METHODS):
        valid = np.isfinite(values[:, i])
        row = dict(
            series=series,
            group=group,
            method=method,
            windows=len(values),
            native_rejected=int((~accepted).sum()),
            withheld_after_gate=int((~valid & accepted).sum()),
            reported=int(valid.sum()),
            within2="",
            wrong="",
            gained_E="",
            lost_E="",
            gained_adaptive="",
            lost_adaptive="",
            lo95_E="",
            hi95_E="",
            lo95_adaptive="",
            hi95_adaptive="",
            mae="",
            p95="",
        )
        if target.all():
            hit = hits[:, i]
            row.update(within2=int(hit.sum()), wrong=int((valid & ~hit).sum()))
            for j, ref in enumerate(METHODS[:2]):
                row["gained_" + ref] = int((hit & ~hits[:, j]).sum())
                row["lost_" + ref] = int((~hit & hits[:, j]).sum())
                lo, hi = interval(ids, hit.astype(int) - hits[:, j].astype(int))
                row["lo95_" + ref], row["hi95_" + ref] = lo, hi
            if valid.any():
                e = errors[valid, i]
                row.update(
                    mae=round(float(e.mean()), 4),
                    p95=round(float(np.quantile(e, 0.95, method="inverted_cdf")), 4),
                )
        yield row


def run(series, indices):
    if series == "replication":
        samples = [
            R2["trace"](i, fs, scene, bias)
            for i in indices
            for fs in (10, 25)
            for scene in R2["SCENES"]
            for bias in R2["BIASES"]
        ]
    elif series == "timing":
        samples = [s for i in indices for fs in (10, 25) for s in changes(i, fs)]
    else:
        raise ValueError(series)
    values, accepted = replay(samples)
    names = np.array([s.scene for s in samples])
    ids = np.array([s.seed for s in samples])
    truth = np.array([s.target for s in samples])
    groups = {name: names == name for name in sorted(set(names))}
    if series == "replication":
        if not np.array_equal(
            values[groups["steady"]], values[groups["swapped"]], equal_nan=True
        ):
            raise ValueError("Identical waveforms distinguished")
        groups["targets"] = np.isfinite(truth)
        groups["without_step_reversal"] = groups["targets"] & ~(
            groups["step"] | groups["reversal"]
        )
    else:
        groups["recent"] = np.isin(names, [f"age_{a}" for a in AGES if a <= 1.2])
        for fs in (10, 25):
            groups[f"recent_{fs}Hz"] = groups["recent"] & np.array(
                [s.fs == fs for s in samples]
            )
    for name, mask in groups.items():
        yield from measure(
            series, name, ids[mask], truth[mask], values[mask], accepted[mask]
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = list(
        run("timing", range(13100, 13102) if args.quick else range(13000, 13032))
    )
    rows.extend(
        run("replication", range(13300, 13302) if args.quick else range(13200, 13232))
    )
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        if row["group"] in ("recent", "targets", "without_step_reversal"):
            print(*row.values())
