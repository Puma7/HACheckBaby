"""Exploratory R2 follow-up. Does a faint signal follow the earlier phase?"""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

R2 = runpy.run_path(str(Path(__file__).with_name("run.py")))
SOURCE = R2["SOURCE"]
SCENES = (
    "faint",
    "weak",
    "drop",
    "step_drop",
    "pause",
    "stop_impulse",
    "held",
    "loud_noise",
    "rival",
    "copy",
)
METHODS = ("E", "adaptive", "continuity")
BIASES = ("none", "neg_up", "pos_down")


def trace(seed, fs, scene, bias):
    """Changes start immediately after 10.8 s. Noise is shared across scenes."""
    base = scene if scene in ("pause", "stop_impulse") else "steady"
    s = R2["trace"](seed, fs, base, "none")
    t = np.rint(s.time * fs) / fs
    last = t > 10.8
    noise = R2["trace"](seed, fs, "noise", "none").x.astype(float)
    x = s.x.astype(float)
    tone = x - noise
    if scene in ("faint", "weak", "drop", "copy"):
        amplitude = {"faint": 0.04, "drop": 0.10}.get(scene, 0.07)
        x[last] = noise[last] + amplitude * tone[last] / 0.32
    elif scene == "held":
        x[last] = tone[~last][-1] + noise[last]
    elif scene == "loud_noise":
        x[last] = 2.5 * noise[last]
    elif scene in ("step_drop", "rival"):
        # Recover the sine and cosine at the transition from adjacent clean samples.
        angle = 2 * np.pi * s.target / (60 * fs)
        sn = tone[~last][-1] / 0.32
        cs = (sn * np.cos(angle) - tone[~last][-2] / 0.32) / np.sin(angle)
        phase = np.arctan2(sn, cs)
        if scene == "step_drop":
            s.target += 8
            theta = phase + 2 * np.pi * s.target / 60 * (t[last] - 10.8)
        else:
            rng = np.random.default_rng(seed + 50000)
            theta = rng.uniform(-np.pi, np.pi) + 2 * np.pi * 0.73 * t[last]
        x[last] = 0.07 * np.sin(theta) + noise[last]
    elif scene not in ("pause", "stop_impulse"):
        raise ValueError(scene)
    if scene in ("copy", "held", "loud_noise", "rival"):
        s.target = math.nan
    s.scene = scene
    dc, slope = R2["BIASES"][bias]
    s.x = (x + dc + slope * t).astype(np.float32)
    return s


def continuity(t, x, e, adaptive):
    """Only override R2 with E if a weak last second follows its earlier phase."""
    if not np.isfinite(e) or t[-1] - t[0] < 5:
        return adaptive
    u = t - t[-1]
    recent = u >= -1
    early = (u >= -5) & (u < -1)
    angle = 2 * np.pi * e / 60 * u
    basis = np.column_stack((np.ones_like(u), u, np.sin(angle), np.cos(angle)))
    coef, _, rank, _ = np.linalg.lstsq(basis[early], x[early], rcond=None)
    if rank != 4 or np.hypot(*coef[2:]) < 0.15:
        return adaptive
    y = x[recent] - basis[recent, :2] @ coef[:2]
    low, high = np.quantile(y, [0.1, 0.9])
    if high - low > 0.20:
        return adaptive
    # Compare medians in the predicted upper and lower thirds. A constant
    # endpoint or an isolated impulse should not reproduce this contrast.
    predicted = basis[recent, 2:] @ coef[2:]
    order = np.argsort(predicted)
    n = len(y) // 3
    contrast = np.median(y[order[-n:]]) - np.median(y[order[:n]])
    return e if contrast >= 0.055 else adaptive


def run(seeds):
    samples = [
        trace(i, fs, scene, bias)
        for i in seeds
        for fs in (10, 25)
        for bias in BIASES
        for scene in SCENES
    ]
    matrix = []
    for s, row in zip(samples, SOURCE["native"](samples), strict=True):
        n, rates = SOURCE["accepted_suffix"](s, row)
        if not n:
            matrix.append((math.nan,) * len(METHODS))
            continue
        t, x = s.time[-n:], s.x[-n:].astype(float)
        e = rates[4]
        adaptive = R2["estimate"](t, x, rates[0], e)[-1]
        matrix.append((e, adaptive, continuity(t, x, e, adaptive)))
    values = np.asarray(matrix)
    names = np.array([s.scene for s in samples])
    if not np.array_equal(
        values[names == "weak"], values[names == "copy"], equal_nan=True
    ):
        raise ValueError("Identical waveforms gave different decisions")
    for scene in SCENES:
        mask = names == scene
        truth = np.array([s.target for s in samples if s.scene == scene])
        errors = abs(values[mask] - truth[:, None])
        hits = errors <= 2 + 1e-5
        for i, method in enumerate(METHODS):
            valid = np.isfinite(values[mask, i])
            reference = np.isfinite(values[mask, 1])
            row = dict(
                scene=scene,
                method=method,
                windows=len(valid),
                reported=int(valid.sum()),
                withheld=int((~valid).sum()),
                more_reports=int((valid & ~reference).sum()),
                fewer_reports=int((~valid & reference).sum()),
                within2="",
                wrong="",
                gained="",
                lost="",
            )
            if np.isfinite(truth).all():
                hit = hits[:, i]
                row.update(
                    within2=int(hit.sum()),
                    wrong=int((valid & ~hit).sum()),
                    gained=int((hit & ~hits[:, 1]).sum()),
                    lost=int((~hit & hits[:, 1]).sum()),
                )
            yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = list(run(range(11100, 11102) if args.quick else range(11000, 11032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        print(*row.values())
