"""Measure A-I on paired traces. Truth never enters either estimator."""

import argparse
import csv
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from models import compare, quadratic_phase

HERE = Path(__file__).resolve().parent
HEADERS = HERE.parents[2] / "esphome/components/checkbaby_mr60bha2"
METHODS = "ABCDEFGHI"
SCENES = (
    "steady",
    "ramp",
    "reversal",
    "step",
    "neighbor",
    "amplitude",
    "impulses",
    "pause",
    "noise",
    "swapped",
)
CHALLENGE = ("crossing", "late_flip")
BAND = 2.0  # engineering criterion in cycles/min
RESAMPLES = 4000


@dataclass
class Input:
    seed: int
    fs: int
    scene: str
    time: np.ndarray
    x: np.ndarray
    target: float


def generate(seed, fs, scene):
    # Physical time is distinct from the reception timestamp fed to estimators.
    rng = np.random.default_rng(seed)
    centre = rng.uniform(34, 68)
    speed = rng.choice([-1, 1]) * rng.uniform(0.35, 1.65)
    a, b = rng.uniform(0, 2 * np.pi, 2)
    t = np.arange(fs * 12 + 1) / fs
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12
    noise = rng.normal(0, 0.016, len(t))
    phase = centre * t
    target = centre
    gain = 0.32
    other = np.zeros_like(t)
    if scene == "ramp":
        phase += speed * 0.5 * (t - 6) ** 2
        target += 6 * speed
    elif scene == "reversal":
        # Derivative is centre + speed*(6-|t-6|).
        phase += speed * (0.5 * t**2 - np.maximum(0, t - 6) ** 2)
    elif scene in ("step", "late_flip"):
        change = 8 * np.sign(speed)
        phase += change * np.maximum(0, t - (9 if scene == "step" else 11.6))
        target += change
    elif scene == "neighbor":
        offset = np.sign(speed) * rng.uniform(3.0, 9.0)
        other += rng.uniform(0.09, 0.28) * np.sin(
            2 * np.pi * (centre + offset) * t / 60 + b
        )
    elif scene == "amplitude":
        gain = 0.32 * (1 + 0.85 * np.sin(2 * np.pi * 0.16 * t + b))
    elif scene == "impulses":
        other[rng.choice(len(t), 4, replace=False)] += rng.choice([-0.5, 0.5], 4)
    elif scene == "pause":
        gain = np.where(t <= 10.8, 0.32, 0.0)
        target = math.nan
    elif scene == "noise":
        gain, target = 0.0, math.nan
    elif scene == "swapped":
        # Deliberately identical to steady. Only the identity of the source changes.
        target = math.nan
    elif scene == "crossing":
        phase += speed * 0.5 * (t - 6) ** 2
        target += 6 * speed
        second = centre * t - speed * 0.5 * (t - 6) ** 2
        other += 0.21 * np.sin(2 * np.pi * second / 60 + b)
    elif scene != "steady":
        raise ValueError(scene)
    x = gain * np.sin(2 * np.pi * phase / 60 + a) + other + noise
    return Input(seed, fs, scene, stamp, x.astype(np.float32), target)


def native(samples, *, checkpoints=None):
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder) / ("native.exe" if os.name == "nt" else "native")
        cmd = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2"]
        if os.name == "nt" and "clang" in Path(compiler).name:
            cmd.append("-fuse-ld=lld")
        subprocess.run(
            [*cmd, "-I", HEADERS, HERE / "replay.cpp", "-o", exe], check=True
        )
        rows = []
        for s in samples:
            if checkpoints is None:
                rows.append(str(len(s.x)))
            else:
                first, stride = checkpoints(s.fs)
                rows.append(f"{-len(s.x)} {first} {stride}")
            rows.extend(f"{t:.17g} {x:.9g}" for t, x in zip(s.time, s.x, strict=True))
        result = subprocess.run(
            [exe],
            input="\n".join(rows) + "\n",
            stdout=subprocess.PIPE,
            text=True,
            check=True,
        )
        return result.stdout.splitlines()


def accepted_suffix(sample, line):
    """Validate a native result and keep the exact suffix selected after motion."""
    status, count, *raw = line.split()
    rates = np.array(raw, dtype=float)
    if len(rates) != 5 or np.any(np.isinf(rates)):
        raise ValueError(line)
    n = int(count)
    if bool(n) != (status == "periodic"):
        raise ValueError("unexpected gate outcome on these synthetic traces")
    if n and (not 16 <= n <= min(256, len(sample.x)) or not np.isfinite(rates[0])):
        raise ValueError("unexpected winning window")
    if not n and np.any(np.isfinite(rates)):
        raise ValueError("estimate escaped the gate")
    return n, rates


def run(split, indices):
    scenes = SCENES + (CHALLENGE if split == "evaluation" else ())
    samples = [
        generate(i, fs, scene) for i in indices for fs in (10, 25) for scene in scenes
    ]
    estimates = []
    for s, line in zip(samples, native(samples), strict=True):
        n, rates = accepted_suffix(s, line)
        # No simulated phase wraps or dedicated second channel. These are precisely
        # the selected suffix timestamps and the total samples (up to an offset).
        extra = (
            compare(s.time[-n:], s.x[-n:].astype(float), rates) if n else [math.nan] * 4
        )
        estimates.append([*rates, *extra])
    matrix = np.asarray(estimates)
    truth = np.array([s.target for s in samples])
    names = np.array([s.scene for s in samples])
    ids = np.array([s.seed for s in samples])
    assert np.array_equal(
        matrix[names == "steady"], matrix[names == "swapped"], equal_nan=True
    )
    assert np.all(np.isnan(matrix[~np.isfinite(matrix[:, 0])]))
    assert np.all(np.isfinite(matrix[names == "steady", 0]))
    assert np.all(np.isnan(matrix[names == "noise"]))
    assert len(samples) == len(indices) * 2 * len(scenes)
    stress = np.isin(names, CHALLENGE)
    subsets = {
        "positive": np.isfinite(truth) & ~stress,
        "negative": ~np.isfinite(truth),
    }
    if stress.any():
        subsets["challenge"] = stress
    for name in (*subsets, *scenes):
        keep = subsets.get(name, names == name)
        yield from measure(split, name, ids[keep], truth[keep], matrix[keep])


def measure(split, scene, ids, truth, values):
    positive = np.all(np.isfinite(truth))
    assert positive or np.all(np.isnan(truth))
    # Resample entire trials, pairing both the methods and all observations
    # sharing a trial. The ±2 criterion is inclusive of float grid roundoff.
    valid = np.isfinite(values)
    errors = np.abs(values - truth[:, None])
    hits = errors <= BAND + 1e-5
    support = np.unique(ids)
    rates = np.array([hits[ids == k].mean(axis=0) for k in support])
    draws = np.random.default_rng(815).integers(
        len(rates), size=(RESAMPLES, len(rates))
    )
    diffs = (rates - rates[:, [0]]) * 100
    lower, upper = np.quantile(diffs[draws].mean(axis=1), [0.025, 0.975], axis=0)
    for i, method in enumerate(METHODS):
        reporting = valid[:, i]
        common = reporting & valid[:, 0]
        out = dict(
            split=split,
            scene=scene,
            method=method,
            windows=len(ids),
            published=int(reporting.sum()),
            withheld=int((~reporting).sum()),
            within2="",
            mae="",
            p95="",
            common_with_A="",
            mae_A_common="",
            net_pp_vs_A="",
            lo95="",
            hi95="",
        )
        if positive:
            out.update(
                within2=int(hits[:, i].sum()),
                common_with_A=int(common.sum()),
                net_pp_vs_A=round(float(diffs[:, i].mean()), 3),
                lo95=round(float(lower[i]), 3),
                hi95=round(float(upper[i]), 3),
            )
            if reporting.any():
                e = errors[reporting, i]
                out.update(
                    mae=round(float(e.mean()), 4),
                    p95=round(float(np.quantile(e, 0.95, method="inverted_cdf")), 4),
                )
            if common.any():
                out["mae_A_common"] = round(float(errors[common, 0].mean()), 4)
        yield out


def checks():
    sample = generate(8002, 25, "impulses")
    # A recorded post-impulse result has a valid 135-sample suffix.
    n, rates = accepted_suffix(sample, "periodic 135 33.6 33.83 34.01 33.95 nan")
    if n != 135 or not np.isnan(rates[-1]):
        raise ValueError("Shortened suffix lost")
    for row in (
        "periodic 257 33.6 33.83 34.01 33.95 nan",
        "periodic 15 33.6 33.83 34.01 33.95 nan",
        "periodic 135 nan 33.83 34.01 33.95 nan",
        "unusable 0 33.6 nan nan nan nan",
    ):
        try:
            accepted_suffix(sample, row)
        except ValueError:
            continue
        raise ValueError(f"Bad native output accepted: {row}")
    t = np.arange(121) / 10
    for slope in (-0.016, 0.0, 0.016):
        x = (
            0.4 * np.sin(2 * np.pi * (0.75 * t + 0.5 * slope * (t - 6) ** 2))
            + 0.005 * t
            + 0.1
        )
        hz, _ = quadratic_phase(t, x, 45)
        assert abs(hz - 60 * (0.75 + 6 * slope)) < 0.01
    assert math.isnan(quadratic_phase(t, np.ones_like(t), 45)[0])
    exact, gain = quadratic_phase(t, 0.32 * np.sin(2 * np.pi * 0.75 * t + 0.4), 45)
    assert abs(exact - 45) < 1e-6 and gain == 0.0
    block = np.array([[30.0, 32.0, 33.0], [30.0, np.nan, 30.0]])
    out = list(
        measure(
            "test",
            "test",
            np.array([1, 2]),
            np.array([30.0, 30.0]),
            np.tile(block, (1, 3)),
        )
    )
    assert [r["within2"] for r in out[:3]] == [2, 1, 1] and out[1]["net_pp_vs_A"] == -50


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--dev-only", action="store_true")
    args = parser.parse_args()
    checks()
    rows = list(
        run("smoke", range(400, 402)) if args.quick else run("development", range(16))
    )
    if not args.dev_only and not args.quick:
        rows.extend(run("evaluation", range(1000, 1048)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        if row["scene"] in ("positive", "negative", "challenge"):
            print(
                *(
                    row[k]
                    for k in (
                        "split",
                        "scene",
                        "method",
                        "windows",
                        "published",
                        "within2",
                        "mae",
                        "p95",
                        "net_pp_vs_A",
                        "lo95",
                        "hi95",
                    )
                )
            )
