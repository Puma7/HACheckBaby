"""Paired source substitution, frequency collisions and single-cell reflections."""

import argparse
import csv
import math
import runpy
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R2 = runpy.run_path(str(HERE.parent / "adaptive/run.py"))
# The R1 physics runner prepends its estimator directory for standalone use.
_saved_path = sys.path.copy()
try:
    center = runpy.run_path(str(HERE.parent / "physics/run.py"))["center"]
finally:
    sys.path[:] = _saved_path

METHODS = ("E", "adaptive", "strict")
TOLERANCE = 2.0 + 1e-5
TARGET = 36.0
RIVALS = (
    ("alone", math.nan, 0),
    ("equal", 36, 0.16),
    ("near", 39, 0.16),
    ("apart", 48, 0.16),
    ("octave", 72, 0.16),
    ("apart_strong", 48, 0.48),
    ("octave_strong", 72, 0.48),
)
ALIASES = (("on_alone", "replacement"), ("on_octave_strong", "harmonic"))


@dataclass(frozen=True)
class Case:
    name: str
    x: np.ndarray
    target: float = TARGET
    rival: float = math.nan


def cases(seed, fs):
    """The clocks, phases and noise are paired within each seed/cadence."""
    rng = np.random.default_rng(seed)
    t = np.arange(12 * fs + 1) / fs
    a, b = rng.uniform(-np.pi, np.pi, 2)
    stamp = t + rng.uniform(-0.085, 0.085, len(t)) / fs
    stamp[0], stamp[-1] = 0, 12
    noise = rng.normal(0, 0.016, len(t))
    wave = np.sin(2 * np.pi * TARGET * t / 60 + a)
    out = []
    for name, rival, amplitude in RIVALS:
        other = amplitude * np.sin(2 * np.pi * rival * t / 60 + b) if amplitude else 0
        out.append(Case("on_" + name, 0.32 * wave + other + noise, TARGET, rival))
        stopped = np.where(t <= 10.8, 0.32 * wave, 0)
        out.append(Case("stop_" + name, stopped + other + noise, math.nan, rival))

    # Change only the physical interpretation, keeping the received bytes equal.
    pairs = {c.name: c.x for c in out}
    out.append(Case("replacement", pairs["on_alone"], math.nan, TARGET))
    out.append(Case("harmonic", pairs["on_octave_strong"]))

    i, q = rng.normal(0, 0.006, (2, len(t)))
    for swing in (0.8, 1.4):
        direct = np.exp(1j * swing * wave) + i + 1j * q
        out.append(Case(f"direct_{swing}", np.angle(direct)))
        for angle in (110, 120, 130):
            z = direct + 2 * np.exp(1j * np.deg2rad(angle))
            out.append(Case(f"static_{angle}_{swing}", np.angle(z)))
            if angle == 120:
                corrected = center(z)
                if corrected is None or np.any(abs(corrected) == 0):
                    raise ValueError("Undefined synthetic circle correction")
                out.append(Case(f"centered_120_{swing}", np.angle(corrected)))
    if len({c.name for c in out}) != 26:
        raise ValueError("Incomplete scene grid")
    return stamp, out


def decisions(values):
    """Only keep agreement when both estimates exist. Count fallback separately."""
    e = values[:, R2["METHODS"].index("E")]
    adaptive = values[:, R2["METHODS"].index("adaptive")]
    local = values[:, R2["METHODS"].index("agree")]
    strict = np.where(abs(e - adaptive) <= TOLERANCE, adaptive, np.nan)
    fallback = np.isfinite(adaptive) & ~np.isfinite(local)
    if np.any(adaptive[fallback] != e[fallback]):
        raise ValueError("R2 fallback semantics changed")
    return np.column_stack((e, adaptive, strict)), fallback


def measure(scene, values, accepted, fallback):
    """Disjoint rate classes, with doubling and no-target outputs as overlays."""
    if np.isfinite(values[~accepted]).any():
        raise ValueError("Estimate escaped the native gate")
    target = abs(values - scene.target) <= TOLERANCE
    rival = abs(values - scene.rival) <= TOLERANCE
    for i, method in enumerate(METHODS):
        valid = np.isfinite(values[:, i])
        t, r = target[:, i], rival[:, i]
        yield dict(
            scene=scene.name,
            method=method,
            windows=len(valid),
            native_rejected=int((~accepted).sum()),
            method_withheld=int((accepted & ~valid).sum()),
            reported=int(valid.sum()),
            target_only=int((t & ~r).sum()),
            rival_only=int((r & ~t).sum()),
            ambiguous=int((t & r).sum()),
            neither=int((valid & ~(t | r)).sum()),
            double_target=int(
                (abs(values[:, i] - 2 * scene.target) <= TOLERANCE).sum()
            ),
            absent_reports=0 if np.isfinite(scene.target) else int(valid.sum()),
            lost_matches_vs_adaptive=int((target[:, 1] & ~t).sum()),
            gained_matches_vs_adaptive=int((t & ~target[:, 1]).sum()),
            reused_E=int((valid & fallback).sum()) if method != "E" else 0,
        )


def run(seeds):
    inputs, groups, references = [], {}, {}
    for seed in seeds:
        for fs in (10, 25):
            stamp, scenes = cases(seed, fs)
            for scene in scenes:
                x = scene.x.astype(np.float32)
                if not np.isfinite(x).all() or np.max(abs(np.diff(x))) >= np.pi:
                    raise ValueError("Replay expects a finite phase without wraps")
                references.setdefault(scene.name, scene)
                groups.setdefault(scene.name, []).append(len(inputs))
                # Neither reference nor scene name enters a rate decision.
                inputs.append(R2["SOURCE"]["Input"](seed, fs, "", stamp, x, math.nan))

    raw, accepted = R2["replay"](inputs)
    rates, fallback = decisions(raw)
    for left, right in ALIASES:
        if not np.array_equal(
            raw[groups[left]], raw[groups[right]], equal_nan=True
        ) or not np.array_equal(accepted[groups[left]], accepted[groups[right]]):
            raise ValueError("Identical waveforms distinguished")
    for scene in references.values():
        mask = groups[scene.name]
        yield from measure(scene, rates[mask], accepted[mask], fallback[mask])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path, help="new comparison CSV")
    args = parser.parse_args()
    rows = list(run(range(15100, 15102) if args.quick else range(15000, 15024)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print("Scene / adaptive reports, target only, rival only, ambiguous, doubled")
    for row in rows:
        if row["method"] == "adaptive":
            print(
                *(
                    row[k]
                    for k in (
                        "scene",
                        "reported",
                        "target_only",
                        "rival_only",
                        "ambiguous",
                        "double_target",
                    )
                )
            )


if __name__ == "__main__":
    main()
