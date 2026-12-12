"""Causal cycle timing on synthetic windows accepted by the native DSP."""

import argparse
import csv
import math
import runpy
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ENDPOINT = HERE.parent / "endpoint"
# Reuse identical signals and compile the actual firmware A-E reference.
sys.path.insert(0, str(ENDPOINT))
try:
    SOURCE = runpy.run_path(str(ENDPOINT / "run.py"))
finally:
    sys.path.pop(0)
SCENES = (*SOURCE["SCENES"], *SOURCE["CHALLENGE"], "gap")
METHODS = ("A", "B", "C", "D", "E", "zeros", "peaks", "phase")
EMPTY = (math.nan,) * 3


def cycle(events, end, period):
    """Three alternating half-cycle events define the latest full cycle."""
    if len(events) < 3 or end - events[-1] > 0.7 * period:
        return math.nan
    dt = np.diff(events[-3:])
    if dt.min() < 0.28 * period or dt.max() > 0.72 * period:
        return math.nan
    return 60 / dt.sum()


def local(t, x, prior):
    """One endpoint. All provided samples precede or equal the endpoint."""
    if (
        len(t) < 30
        or not 19.8 <= prior <= 90
        or not np.isfinite(x).all()
        or not np.isfinite(t).all()
        or np.any((np.diff(t) <= 0) | (np.diff(t) > 0.15))
    ):
        return EMPTY
    period = 60 / prior
    # Uniform reconstruction of just the last 5 s using the observed cadence.
    fs = round((len(t) - 1) / (t[-1] - t[0]))
    if fs < 8 or fs > 100 or t[-1] - t[0] < 5:
        return EMPTY
    grid = np.arange(-5 * fs, 1) / fs
    x = np.interp(grid, t - t[-1], x)
    # Symmetric short smoother, dropping its incomplete edges. All event
    # times are relative to the original endpoint, including this lag.
    n = max(1, round(0.12 * fs))
    support = np.arange(-n, n + 1) / fs
    kernel = np.exp(-0.5 * (support / 0.055) ** 2)
    y = np.convolve(x, kernel / kernel.sum(), mode="valid")
    grid = grid[n:-n]
    if np.ptp(y[grid >= -1]) < 0.10:
        return EMPTY

    i = np.flatnonzero(np.signbit(y[:-1]) != np.signbit(y[1:]))
    roots = grid[i] - y[i] / (fs * (y[i + 1] - y[i]))
    zeros = cycle(roots, 0, period)

    # Parabolic vertex at each sign-consistent, non-flat extremum.
    dy = np.diff(y)
    i = 1 + np.flatnonzero(dy[:-1] * dy[1:] < 0)
    i = i[y[i] * np.sign(dy[i - 1]) > 0.05]
    offset = 0.5 * (dy[i - 1] + dy[i]) / (dy[i - 1] - dy[i])
    peaks = math.nan
    if len(i) >= 3 and np.all(y[i[-3:-1]] * y[i[-2:]] < 0):
        peaks = cycle(grid[i] + offset / fs, 0, period)

    # A sine and its derivative scaled by A's angular frequency approximate
    # a quadrature pair. Regress the unwrapped angle over the latest 1.65 s.
    q = np.gradient(y, 1 / fs, edge_order=2) * period / (2 * np.pi)
    recent = grid >= -1.65
    phase = math.nan
    if np.min(np.hypot(y[recent], q[recent])) > 0.05:
        theta = np.unwrap(np.arctan2(y[recent], q[recent]))
        dt = grid[recent] - grid[recent].mean()
        omega = (dt @ theta) / (dt @ dt)
        if np.std(theta - omega * dt) < 0.35:
            phase = omega * 60 / (2 * np.pi)
    return tuple(v if 19.8 <= v <= 90 else math.nan for v in (zeros, peaks, phase))


def make(seed, fs, scene):
    sample = SOURCE["generate"](seed, fs, "steady" if scene == "gap" else scene)
    if scene == "gap":
        keep = (sample.time < 10) | (sample.time >= 10.4)
        sample.time, sample.x = sample.time[keep], sample.x[keep]
        sample.scene = scene
    return sample


def estimates(samples):
    result = []
    for sample, row in zip(samples, SOURCE["native"](samples), strict=True):
        status, count, *raw = row.split()
        rates = [float(v) for v in raw]
        n = int(count)
        if len(rates) != 5 or bool(n) != (status == "periodic"):
            raise ValueError(f"Unexpected reference result {row}")
        extra = EMPTY
        if n:
            if n != min(256, len(sample.x)) or not math.isfinite(rates[0]):
                raise ValueError("Unexpected DSP support")
            extra = local(sample.time[-n:], sample.x[-n:], rates[0])
        elif not all(math.isnan(v) for v in rates):
            raise ValueError("Rate despite rejected input")
        result.append([*rates, *extra])
    return np.array(result)


def measure(split, name, rates, truth):
    positive = np.isfinite(truth)
    if not (positive.all() or not positive.any()):
        raise ValueError("Use separate groups for positive and negative controls")
    errors = abs(rates - truth[:, None])
    hits = errors <= 2 + 1e-5
    for i, method in enumerate(METHODS):
        valid = np.isfinite(rates[:, i])
        e = errors[valid, i]
        scored = positive.all()
        gain = hits[:, i] & ~hits[:, 4]
        loss = hits[:, 4] & ~hits[:, i]
        yield dict(
            split=split,
            scene=name,
            method=method,
            windows=len(rates),
            reported=int(valid.sum()),
            within2=int(hits[:, i].sum()) if scored else "",
            hit_pct=round(float(hits[:, i].mean()) * 100, 2) if scored else "",
            gained_vs_E=int(gain.sum()) if scored else "",
            lost_vs_E=int(loss.sum()) if scored else "",
            mae=round(float(e.mean()), 4) if scored and e.size else "",
            p95=round(float(np.quantile(e, 0.95, method="inverted_cdf")), 4)
            if scored and e.size else "",
        )


def run(split, seeds):
    samples = [make(i, fs, s) for i in seeds for fs in (10, 25) for s in SCENES]
    m = estimates(samples)
    names = np.array([s.scene for s in samples])
    truth = np.array([s.target for s in samples])
    if not np.array_equal(m[names == "steady"], m[names == "swapped"], equal_nan=True):
        raise ValueError("Identical waveforms distinguished")
    if not np.isnan(m[np.isin(names, ["gap", "noise"])]).all():
        raise ValueError("Publication on gap or noise")
    for group in ("targets", "controls", *SCENES):
        keep = names == group
        if group in ("targets", "controls"):
            keep = np.isfinite(truth) == (group == "targets")
        yield from measure(split, group, m[keep], truth[keep])


def checks():
    for fs in (10, 25):
        t = np.arange(12 * fs + 1) / fs
        x = 0.32 * np.sin(2 * np.pi * 0.8 * t + 0.5)
        if not np.all(np.abs(np.array(local(t, x, 48)) - 48) < 0.25):
            raise ValueError("Clean cycle check")
        if not np.isnan(local(t, 0 * x, 48)).all():
            raise ValueError("Constant input")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true")
    mode.add_argument("--dev-only", action="store_true")
    parser.add_argument("--out", type=Path, help="new aggregate CSV file")
    args = parser.parse_args()
    checks()
    if args.quick:
        rows = list(run("smoke", range(7000, 7002)))
    else:
        rows = list(run("dev", range(5000, 5008)))
        if not args.dev_only:
            rows.extend(run("eval", range(6000, 6032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        if row["scene"] in ("targets", "controls"):
            print(*[row[k] for k in ("split", "scene", "method", "windows",
                                     "reported", "within2", "hit_pct", "mae")])


if __name__ == "__main__":
    main()
