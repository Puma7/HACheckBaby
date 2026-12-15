"""Matched physical clocks and a single native processor per synthetic stream."""

import math
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R3 = runpy.run_path(str(HERE.parent / "r3/run.py"))
SOURCE = R3["SOURCE"]
AGES = tuple(i * 4 / 10 for i in range(1, 9))
WEAK = {f"weak{n}": n / 100 for n in (4, 7, 10)}
SCENES = (
    "steady",
    "step",
    "slip",
    "smooth",
    "both",
    *WEAK,
    *(s + "_step" for s in WEAK),
    "stop",
    "impulse",
    "loud",
    "restart",
    "replacement",
    "on_equal",
    "off_equal",
    "on_near",
    "off_near",
    "on_apart",
    "off_apart",
)
RIVALS = {"equal": 0, "near": 3, "apart": 12}


def streams(seed, fs):
    rng = np.random.default_rng(seed)
    t = np.arange(1 + round(15.2 * fs)) / fs
    rate = rng.uniform(36, 60)
    jump = rng.choice([-1, 1]) * rng.uniform(5, 12)
    start, second = rng.uniform(-np.pi, np.pi, 2)
    gain = rng.uniform(0.25, 0.38)
    drift = rng.uniform(-0.3, 0.3) + rng.uniform(-0.03, 0.03) * t
    harmonic = rng.uniform(-0.08, 0.08)
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0] = 0
    stamp[12 * fs :: round(0.4 * fs)] = t[12 * fs :: round(0.4 * fs)]
    noise = rng.normal(size=len(t) + 1)
    z = (noise[1:] + 0.5 * noise[:-1]) / math.sqrt(1.25)
    elapsed = np.maximum(0, t - 12)
    after = elapsed > 0
    for scene in SCENES:
        active = np.ones(len(t), dtype=bool)
        sigma = np.full(len(t), 0.016)
        step = scene in ("step", "both") or scene.endswith("_step")
        a = start + np.pi / 30 * (rate * t + (jump * elapsed if step else 0))
        if scene in ("slip", "smooth", "both"):
            fraction = np.minimum(elapsed / 0.25, 1) if scene == "smooth" else after
            a += np.pi / 30 * jump * 1.2 * fraction * (-0.5 if scene == "both" else 1)
        amp = np.full(len(t), gain)
        if scene.startswith("weak"):
            amp[after] = WEAK[scene.split("_")[0]]
        if scene in ("stop", "impulse", "loud", "restart") or scene.startswith("off_"):
            active[after] = False
            if scene == "restart":
                active[t > 14] = True
            if scene == "loud":
                sigma[after] = 0.06
        y = active * amp * (np.sin(a) + harmonic * np.sin(2 * a))
        if scene == "impulse":
            y[round(12.6 * fs)] += 0.35
        rival = math.nan
        if scene.startswith(("on_", "off_")):
            rival = rate + RIVALS[scene.split("_")[1]]
            y += 0.18 * np.sin(np.pi / 30 * rival * t + second)
        if scene == "replacement":
            active[after] = False
            rival = rate
        truth = np.where(active, rate + (jump * after if step else 0), np.nan)
        yield scene, stamp, (drift + y + sigma * z).astype(np.float32), truth, rival


def samples(seeds):
    for seed in seeds:
        for fs in (10, 25):
            for scene, stamp, x, truth, rival in streams(seed, fs):
                for age in AGES:
                    n = 1 + round((12 + age) * fs)
                    yield (
                        age,
                        rival,
                        SOURCE["Input"](
                            seed, fs, scene, stamp[:n], x[:n], truth[n - 1]
                        ),
                    )
