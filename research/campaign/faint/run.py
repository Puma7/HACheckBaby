"""Can a residual veto reject stale adaptive estimates without losing faint hits?"""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

WEAK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "adaptive/weak.py"))
SOURCE = WEAK["SOURCE"]
METHODS = (*WEAK["METHODS"], "veto")
CONTINUING = ("faint", "weak", "drop")
TARGETS = (*CONTINUING, "step_drop")


def veto(t, x, rate):
    """Keep the original candidate only if its earlier phase predicts recent motion."""
    if (
        not 19.8 <= rate <= 90
        or len(t) != len(x)
        or len(t) < 30
        or not np.isfinite(t).all()
        or not np.isfinite(x).all()
        or t[-1] - t[0] < 5
        or np.any((np.diff(t) <= 0) | (np.diff(t) > 0.15))
    ):
        return math.nan
    u = t - t[-1]
    early = (u >= -5) & (u < -1)
    recent = u >= -1
    phase = 2 * np.pi * rate / 60 * u
    basis = np.column_stack((np.ones_like(u), u, np.sin(phase), np.cos(phase)))
    coef, _, rank, _ = np.linalg.lstsq(basis[early], x[early], rcond=None)
    if rank != 4:
        return math.nan
    observed = x[recent] - basis[recent, :2] @ coef[:2]
    predicted = basis[recent, 2:] @ coef[2:]
    # Allow a constant offset and a positive change of amplitude, no phase reset.
    observed -= observed.mean()
    predicted -= predicted.mean()
    power = predicted @ predicted
    if power < 1e-12 or observed @ observed < 1e-12:
        return math.nan
    gain = (observed @ predicted) / power
    residual = observed - gain * predicted
    rms = np.sqrt(np.mean(residual**2))
    if gain <= 0 or rms > 0.022 or rms > 0.55 * np.sqrt(np.mean(observed**2)):
        return math.nan
    return rate


def replay(samples):
    values = np.full((len(samples), len(METHODS)), np.nan)
    accepted = np.zeros(len(samples), dtype=bool)
    paired = zip(samples, SOURCE["native"](samples), strict=True)
    for i, (s, row) in enumerate(paired):
        n, rates = SOURCE["accepted_suffix"](s, row)
        if n:
            accepted[i] = True
            t, x = s.time[-n:], s.x[-n:].astype(float)
            e = rates[4]
            adaptive = WEAK["R2"]["estimate"](t, x, rates[0], e)[-1]
            continuity = WEAK["continuity"](t, x, e, adaptive)
            values[i] = e, adaptive, continuity, veto(t, x, adaptive)
    return values, accepted


def measure(scene, truth, values, accepted):
    target = scene in TARGETS
    if not len(truth) or not (np.isfinite(truth) if target else np.isnan(truth)).all():
        raise ValueError("Unexpected target labels")
    reports = np.isfinite(values)
    if reports[~accepted].any():
        raise ValueError("Output outside native gate")
    kept = reports[:, -1]
    if not np.array_equal(values[kept, -1], values[kept, 1]):
        raise ValueError("Veto invented or changed an adaptive estimate")
    hits = abs(values - truth[:, None]) <= 2 + 1e-5
    for i, method in enumerate(METHODS):
        valid = reports[:, i]
        row = dict(
            scene=scene,
            method=method,
            windows=len(valid),
            native_accepted=int(accepted.sum()),
            reported=int(valid.sum()),
            withheld=int((~valid).sum()),
            fewer_reports=int((~valid & reports[:, 1]).sum()),
            more_reports=int((valid & ~reports[:, 1]).sum()),
            within2="",
            wrong="",
            gained="",
            lost="",
        )
        if target:
            hit = hits[:, i]
            row.update(
                within2=int(hit.sum()),
                wrong=int((valid & ~hit).sum()),
                gained=int((hit & ~hits[:, 1]).sum()),
                lost=int((~hit & hits[:, 1]).sum()),
            )
        yield row


def run(seeds):
    samples = [
        WEAK["trace"](seed, fs, scene, bias)
        for seed in seeds
        for fs in (10, 25)
        for bias in WEAK["BIASES"]
        for scene in WEAK["SCENES"]
    ]
    values, accepted = replay(samples)
    scenes = np.array([s.scene for s in samples])
    truth = np.array([s.target for s in samples])
    if not np.array_equal(
        values[scenes == "weak"], values[scenes == "copy"], equal_nan=True
    ):
        raise ValueError("Identical waveforms gave different decisions")
    for scene in WEAK["SCENES"]:
        mask = scenes == scene
        yield from measure(scene, truth[mask], values[mask], accepted[mask])


def conclusions(rows):
    """A failed hypothesis is a result. Silence alone cannot pass this test."""
    pairs = {(r["scene"], r["method"]): r for r in rows}
    for scene in WEAK["SCENES"]:
        baseline = pairs[scene, "adaptive"]
        proposed = pairs[scene, "veto"]
        if scene in CONTINUING:
            hits = baseline["within2"]
            if not hits:
                yield scene, "inconclusive"
                continue
            passed = 10 * proposed["within2"] >= 9 * hits
        elif scene == "step_drop":
            passed = proposed["wrong"] < baseline["wrong"]
        elif scene in ("loud_noise", "rival"):
            passed = proposed["reported"] < baseline["reported"]
        else:
            passed = proposed["reported"] <= baseline["reported"]
        yield scene, "pass" if passed else "fail"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = list(run(range(14100, 14102) if args.quick else range(14000, 14024)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for row in rows:
        print(*row.values())
    print("Veto criteria", dict(conclusions(rows)))
