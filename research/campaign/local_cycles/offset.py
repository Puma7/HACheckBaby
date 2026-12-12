"""Independent paired sensitivity of local crossings to baseline and drift."""

import argparse
import csv
import math
from pathlib import Path

import numpy as np
from run import SCENES, SOURCE, local, make

BIASES = ("none", "dc", "drift")
METHODS = ("E", "raw", "mean", "line", "midrange")


def trace(seed, fs, scene, bias):
    s = make(seed, fs, scene)
    # Offsets follow the original physical sampling times, including gaps.
    physical = np.rint(s.time * fs) / fs
    delta = {"none": 0.0, "dc": 0.35, "drift": 0.035 * physical}[bias]
    s.x = (s.x.astype(float) + delta).astype(np.float32)
    return s


def crossings(t, x, prior):
    t = t - t[-1]
    use = t >= -5
    recent = x[t >= -3]
    centre = x[use].mean()
    z = t - t[use].mean()
    slope = (z[use] @ (x[use] - centre)) / (z[use] @ z[use])
    midpoint = (recent.min() + recent.max()) / 2
    adjusted = (x, x - centre, x - centre - slope * z, x - midpoint)
    return [local(t, y, prior)[0] for y in adjusted]


def estimates(samples):
    results = []
    for s, row in zip(samples, SOURCE["native"](samples), strict=True):
        status, count, *raw = row.split()
        rates = [float(v) for v in raw]
        n = int(count)
        if bool(n) != (status == "periodic") or len(rates) != 5:
            raise ValueError(f"Native result {row}")
        extra = [math.nan] * 4
        if n:
            # A motion transient can shorten the accepted suffix. Preserve
            # the native decision exactly, including post-motion windows.
            if not 16 <= n <= min(256, len(s.x)) or not math.isfinite(rates[0]):
                raise ValueError("Unexpected DSP support")
            extra = crossings(s.time[-n:], s.x[-n:].astype(float), rates[0])
        elif not all(math.isnan(r) for r in rates):
            raise ValueError("Native gate bypass")
        results.append([rates[4], *extra])
    return np.array(results)


def summaries(bias, name, rates, truth):
    errors = abs(rates - truth[:, None])
    hits = errors <= 2 + 1e-5
    scored = np.isfinite(truth).all()
    for i, method in enumerate(METHODS):
        valid = np.isfinite(rates[:, i])
        e = errors[valid, i]
        yield dict(
            bias=bias,
            scene=name,
            method=method,
            windows=len(rates),
            reported=int(valid.sum()),
            within2=int(hits[:, i].sum()) if scored else "",
            gained_vs_raw=int((hits[:, i] & ~hits[:, 1]).sum()) if scored else "",
            lost_vs_raw=int((hits[:, 1] & ~hits[:, i]).sum()) if scored else "",
            mae=round(float(e.mean()), 4) if scored and e.size else "",
        )


def run(seeds):
    samples = [
        trace(i, fs, scene, bias)
        for i in seeds for fs in (10, 25) for scene in SCENES for bias in BIASES
    ]
    table = estimates(samples)
    if len(table) != len(seeds) * 2 * len(SCENES) * len(BIASES):
        raise ValueError("Incomplete paired replay")
    names = np.array([s.scene for s in samples[::len(BIASES)]])
    truth = np.array([s.target for s in samples[::len(BIASES)]])
    for index, bias in enumerate(BIASES):
        m = table[index::len(BIASES)]
        if not np.array_equal(
            m[names == "steady"], m[names == "swapped"], equal_nan=True
        ):
            raise ValueError("Identical waveforms distinguished")
        if not np.isnan(m[np.isin(names, ["gap", "noise"])]).all():
            raise ValueError("Unexpected gap or noise output")
        for group in ("targets", "controls", *SCENES):
            keep = names == group
            if group in ("targets", "controls"):
                keep = np.isfinite(truth) == (group == "targets")
            yield from summaries(bias, group, m[keep], truth[keep])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path, help="new offset summary CSV")
    args = parser.parse_args()
    rows = list(run(range(8100, 8102) if args.quick else range(8000, 8032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        if row["scene"] in ("targets", "controls"):
            print(*row.values())


if __name__ == "__main__":
    main()
