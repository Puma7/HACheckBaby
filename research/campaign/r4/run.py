"""One record per stream. Keep each decision for independent paired scoring."""

import argparse
import csv
import math
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = runpy.run_path(str(HERE / "streams.py"))
R3, SOURCE, AGES = (DATA[k] for k in ("R3", "SOURCE", "AGES"))
compete = runpy.run_path(str(HERE / "model.py"))["compete"]
cpp = runpy.run_path(str(HERE.parent / "c6/run.py"))["cpp"]
METHODS = ("E", "adaptive", "piecewise", "competition")


def replay(samples):
    """No labels or injected rates passed to the estimators."""
    stride = len(AGES)
    native = SOURCE["native"](
        samples[stride - 1 :: stride],
        checkpoints=lambda fs: (round(12.4 * fs) + 1, round(0.4 * fs)),
    )
    values = np.full((len(samples), len(METHODS)), math.nan)
    accepted = np.zeros(len(samples), dtype=bool)
    port_input = []
    for i, (s, row) in enumerate(zip(samples, native, strict=True)):
        n, rates = SOURCE["accepted_suffix"](s, row)
        if not n:
            continue
        accepted[i] = True
        t, x = s.time[-n:], s.x[-n:].astype(float)
        prior, e = rates[0], rates[4]
        r2 = R3["R2"]["estimate"](t, x, prior, e)[-1]
        step = R3["piecewise"](t, x, prior, r2)
        values[i] = e, r2, step, compete(t, x, prior, step)
        port_input.append(f"{n} {prior:.17g} {e if np.isfinite(e) else -1:.17g}")
        port_input.append(
            "\n".join(f"{a:.17g} {b:.9g}" for a, b in zip(t, x, strict=True))
        )
    port = cpp(port_input, HERE / "port.cpp")
    if len(port) != accepted.sum() or np.isinf(port).any():
        raise ValueError("Malformed port output")
    reported = np.isfinite(values)
    if (
        np.isinf(values).any()
        or reported[~accepted].any()
        or not np.array_equal(reported[:, 1], reported[:, 2])
        or np.any(reported[:, 3] & ~reported[:, 2])
    ):
        raise ValueError("Unexpected coverage")
    reference = values[accepted, 1]
    diff = abs(port - reference)
    if not (np.isfinite(reference).any() and np.isnan(reference).any()):
        raise ValueError("Need both reports and omissions")
    print(
        f"Host R2: {len(port)} accepted, {np.isfinite(port).sum()} reports, "
        f"max shared difference {np.nanmax(diff):.9g}/min"
    )
    parity = np.full(len(samples), "-", dtype="U1")
    parity[accepted] = np.select(
        [np.isnan(port) != np.isnan(reference), diff > 0.001, np.isfinite(port)],
        ["M", "D", "Y"],
        default="N",
    )
    return values, accepted, parity


def score(value, target, rival):
    if not math.isfinite(value):
        return "-"
    if not math.isfinite(target):
        return "R" if abs(value - rival) <= R3["BAND"] else "C"
    hit = abs(value - target) <= R3["BAND"]
    if abs(value - rival) <= R3["BAND"]:
        return "A" if hit else "F"
    return "H" if hit else "W"


def run(seeds):
    trials = list(DATA["samples"](seeds))
    samples = [s for _, _, s in trials]
    values, accepted, parity = replay(samples)
    for i in range(0, len(samples), len(AGES)):
        section = slice(i, i + len(AGES))
        s = samples[i]
        if s.scene == "steady":
            base = values[section], accepted[section], parity[section]
        if s.scene == "replacement":
            for before, after in zip(
                base, (values[section], accepted[section], parity[section]), strict=True
            ):
                if not np.array_equal(
                    before, after, equal_nan=before.dtype.kind == "f"
                ):
                    raise ValueError("Source labels affected decisions")
        row = dict(
            scene=s.scene,
            fs=s.fs,
            seed=s.seed,
            native="".join("Y" if valid else "-" for valid in accepted[section]),
            parity="".join(parity[section]),
        )
        for j, name in enumerate(METHODS):
            row[name] = "".join(
                score(v, sample.target, rival)
                for v, (_, rival, sample) in zip(
                    values[section, j], trials[section], strict=True
                )
            )
        yield row


def summary(rows):
    for scene in DATA["SCENES"]:
        subset = [r for r in rows if r["scene"] == scene]
        hits = np.array([[r[m][2] in "HA" for m in METHODS] for r in subset], dtype=int)
        reports = [sum(r[m][2] != "-" for r in subset) for m in METHODS]
        late = [sum(any(c in "CR" for c in r[m][2:]) for r in subset) for m in METHODS]
        ci = R3["interval"](
            np.array([r["seed"] for r in subset]), hits[:, 3] - hits[:, 2]
        )
        print(
            scene,
            "hits@1.2",
            hits.sum(axis=0).tolist(),
            "reports",
            reports,
            "late control streams",
            late,
            "paired hit delta CI vs R3",
            ci,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    records = list(run(range(21100, 21102) if args.quick else range(21000, 21032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
    summary(records)
    if any(set(r["parity"]) & {"M", "D"} for r in records):
        raise SystemExit("C++ R2 disagrees with Python")
