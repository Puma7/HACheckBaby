"""R5. Real adapter on synthetic input, offline estimates on completed records."""

import argparse
import csv
import math
import os
import runpy
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R4 = runpy.run_path(str(HERE.parent / "r4/run.py"))
decode = runpy.run_path(str(ROOT / "research/records.py"))["decode"]
support = runpy.run_path(str(HERE / "model.py"))["support"]
TIMES = tuple(range(14000, 26001, 2000))
GAPS = {"equal": 0, "near": 3, "apart": 12}
STOPS = ("hold", "loud", "colored")
ACTIVE = ("steady", "step", "weak", "weak_step", "restart")
SCENES = (
    *ACTIVE,
    *STOPS,
    *(mode + "_" + gap for gap in GAPS for mode in ("on", "off")),
    "replacement",
)
METHODS = ("E", "R2", "R4", "R5")


def cases(seed, fs):
    """Control trajectories are in physical milliseconds, independent of output."""
    rng = np.random.default_rng(seed)
    ms = np.arange(1000 // fs, 26501, 1000 // fs)
    t = ms / 1000
    event = int(rng.integers(14200, 15801))
    after = ms >= event
    rate = int(rng.integers(36, 55))
    jump = int(rng.choice([-8, 8]))
    a, b = rng.uniform(-np.pi, np.pi, 2)
    amplitude = rng.uniform(0.26, 0.38)
    drift = rng.uniform(-0.2, 0.2) + rng.uniform(-0.022, 0.022) * t
    phase = a + np.pi / 30 * rate * t
    frozen = amplitude * np.sin(a + np.pi / 30 * rate * event / 1000)
    z = rng.normal(size=len(t))
    noise = 0.016 * z
    colored = rng.normal(size=len(t))
    alpha = math.exp(-1 / (fs * 0.25))
    for k in range(1, len(colored)):
        colored[k] = alpha * colored[k - 1] + math.sqrt(1 - alpha**2) * colored[k]
    for name in SCENES:
        changed = name in ("step", "weak_step")
        angle = (
            phase + np.pi / 30 * jump * np.maximum(0, t - event / 1000)
            if changed
            else phase
        )
        wave = amplitude * np.sin(angle)
        if name in ("weak", "weak_step"):
            wave[after] *= 0.07 / amplitude
        absent = name in STOPS or name.startswith("off_") or name == "restart"
        if absent:
            stopped = after.copy()
            if name == "restart":
                stopped &= ms < event + 6000
            wave[stopped] = frozen
        if name == "loud":
            wave[after] += 0.044 * z[after]
        if name == "colored":
            wave[after] += 0.06 * colored[after]
        rival = None
        if name.startswith(("on_", "off_")):
            rival = rate + GAPS[name.split("_")[1]]
            wave += 0.18 * np.sin(b + np.pi / 30 * rival * t)
        target = (
            None
            if absent or name == "replacement"
            else rate + jump
            if changed
            else rate
        )
        ref = [
            (0, event, rate, rival),
            (event, 26501, target, rate if name == "replacement" else rival),
        ]
        if name == "restart":
            ref[1] = (event, event + 6000, None, None)
            ref.append((event + 6000, 26501, rate, None))
        yield name, ref, (wave + noise + drift).astype(np.float32)


def adapter(inputs, *, ticks=13, with_status=False, adaptive=False):
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    src = ROOT / "esphome/components/checkbaby_mr60bha2"
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("adapter.exe" if os.name == "nt" else "adapter")
        flags = ["-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2"]
        if os.name == "nt" and "clang" in Path(compiler).name:
            flags.append("-fuse-ld=lld")
        subprocess.run(
            [
                compiler,
                *flags,
                "-I",
                ROOT / "esphome/tests/stubs",
                "-I",
                src,
                HERE / "adapter.cpp",
                src / "checkbaby_mr60bha2.cpp",
                "-o",
                exe,
            ],
            check=True,
        )
        data = "".join(
            f"{fs} {ticks} " + " ".join(f"{v:.9g}" for v in x) + "\n"
            for fs, x in inputs
        )
        lines = subprocess.run(
            [exe, "R4"] if adaptive else [exe],
            input=data,
            text=True,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.splitlines()
    if len(lines) != ticks * len(inputs):
        raise ValueError("Incomplete adapter stream")
    for start in range(0, len(lines), ticks):
        capture = []
        for i, line in enumerate(lines[start : start + ticks], 1):
            ident, published, status, state = line.split(" ", 3)
            if int(ident) != i:
                raise ValueError("Skipped heartbeat")
            record = (i * 2000, i, int(published), state)
            capture.append((*record, status) if with_status else record)
        yield capture


def estimates(fs, x, capture, times=TIMES):
    """The estimator has no intervention time, source identity or reference."""
    values = np.full((len(times), len(METHODS)), math.nan)
    valid = []
    for j, (at, ident, published, state) in enumerate(capture[-len(times) :]):
        if at != times[j]:
            raise ValueError("Unexpected clock")
        if state == "waiting":
            valid.append("-")
            continue
        fields = state.split(",")
        config, rates = decode(fields)
        if (
            config != ("I", 31, 12, 0.02, 0.5)
            or int(fields[1]) != ident
            or float(fields[2]) * 1000 != at
            or not at <= published <= at + 500
        ):
            raise ValueError("Old or incompatible lab record")
        valid.append("Y")
        n = int(fields[8])
        end = at * fs // 1000
        if abs((n - 1) / fs - float(fields[9])) > 0.00051 or n > end:
            raise ValueError("Cannot reconstruct accepted suffix")
        t = np.arange(end - n + 1, end + 1) / fs
        y = x[end - n : end].astype(float)
        prior, e = rates[0], rates[4] if rates[4] is not None else math.nan
        r2 = R4["R3"]["R2"]["estimate"](t, y, prior, e)[-1]
        step = R4["R3"]["piecewise"](t, y, prior, r2)
        r4 = R4["compete"](t, y, prior, step)
        values[j] = e, r2, r4, support(t, y, r4)
    return "".join(valid), values


def score(value, target, rival):
    if math.isnan(value):
        return "-"
    other = rival is not None and abs(value - rival) <= 2
    if target is None:
        return "R" if other else "C"
    if abs(value - target) <= 2:
        return "A" if other else "H"
    return "F" if other else "W"


def run(seeds):
    trials = [
        (seed, fs, name, ref, x)
        for seed in seeds
        for fs in (10, 25)
        for name, ref, x in cases(seed, fs)
    ]
    captures = adapter([(fs, x) for _, fs, _, _, x in trials])
    for (seed, fs, name, ref, x), capture in zip(trials, captures, strict=True):
        records, values = estimates(fs, x, capture)
        if name == "steady":
            base = x, capture, values
        if name == "replacement":
            if (
                not np.array_equal(base[0], x)
                or base[1] != capture
                or not np.array_equal(base[2], values, equal_nan=True)
            ):
                raise ValueError("Attribution leaked into decisions")
        row = dict(scene=name, fs=fs, seed=seed, event_ms=ref[0][1], completed=records)
        for k, m in enumerate(METHODS):
            row[m] = "".join(
                score(value, target, rival)
                for at, value in zip(TIMES, values[:, k], strict=True)
                for start, end, target, rival in ref
                if start <= at < end
            )
        yield row


def summary(rows):
    for name in SCENES:
        for fs in (10, 25):
            group = [r for r in rows if r["scene"] == name and r["fs"] == fs]
            if name in STOPS or name.startswith("off_") or name == "replacement":
                print(
                    name,
                    fs,
                    "any post-stop report",
                    *[
                        sum(any(c in "CR" for c in r[m][2:6]) for r in group)
                        for m in METHODS
                    ],
                    "incomplete",
                    sum("-" in r["completed"][2:6] for r in group),
                )
            else:
                index = 5 if name == "restart" else 2
                print(
                    name,
                    fs,
                    "hits",
                    *[sum(r[m][index] in "HA" for r in group) for m in METHODS],
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    rows = list(run(range(26100, 26102) if args.quick else range(26000, 26032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    summary(rows)
