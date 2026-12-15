"""Frozen extension after the missing restart records at 24 s.

Seeds 27000-27031. Compare a phase-continuous restart with resuming the
running oscillator, plus steady and no-restart controls. At 30 s require
>=90% of all 64 trials to report a target-only hit at both 28 and 30 s.
Also count later recovery through 42 s. No output allowed from 18 through
42 s in permanent stops. Missing records are never successful hits.
"""

import argparse
import csv
import runpy
from pathlib import Path

import numpy as np

MAIN = runpy.run_path(str(Path(__file__).with_name("run.py")))
TIMES = tuple(range(14000, 42001, 2000))
STATUS = {
    "periodic": "P",
    "no_motion": "N",
    "unusable": "U",
    "gross_motion": "G",
    "bed_empty": "B",
    "raw_low": "L",
}
SCENES = (
    "steady",
    "stop",
    "resume",
    "running",
    "near_stop",
    "near_resume",
    "near_steady",
)


def cases(seed, fs):
    rng = np.random.default_rng(seed)
    ms = np.arange(1000 // fs, 42501, 1000 // fs)
    event = int(rng.integers(14200, 15801))
    rate = int(rng.integers(36, 55))
    amplitude = rng.uniform(0.26, 0.38)
    a, b = rng.uniform(-np.pi, np.pi, 2)
    background = (
        rng.uniform(-0.2, 0.2)
        + rng.uniform(-0.022, 0.022) * ms / 1000
        + rng.normal(0, 0.016, len(ms))
    )
    for name in SCENES:
        near = name.startswith("near_")
        mode = name.removeprefix("near_")
        if mode == "stop":
            clock = np.minimum(ms, event)
        elif mode == "resume":
            clock = ms - np.clip(ms - event, 0, 6000)
        elif mode == "running":
            clock = np.where((ms >= event) & (ms < event + 6000), event, ms)
        else:
            clock = ms
        x = background + amplitude * np.sin(a + np.pi / 30000 * rate * clock)
        if near:
            x += 0.18 * np.sin(b + np.pi / 30000 * (rate + 3) * ms)
        truth = [
            None
            if mode != "steady"
            and at >= event
            and (mode == "stop" or at < event + 6000)
            else rate
            for at in TIMES
        ]
        yield name, event, truth, rate + 3 if near else None, x.astype(np.float32)


def run(seeds):
    trials = [
        (seed, fs, *case)
        for seed in seeds
        for fs in (10, 25)
        for case in cases(seed, fs)
    ]
    logs = MAIN["adapter"](
        [(tr[1], tr[-1]) for tr in trials], ticks=21, with_status=True
    )
    for (seed, fs, name, event, truth, rival, x), capture in zip(
        trials, logs, strict=True
    ):
        records, values = MAIN["estimates"](
            fs, x, [entry[:4] for entry in capture], TIMES
        )
        status = "".join(STATUS[entry[-1]] for entry in capture[-len(TIMES) :])
        row = dict(
            scene=name,
            fs=fs,
            seed=seed,
            event_ms=event,
            status=status,
            completed=records,
        )
        for k, m in enumerate(MAIN["METHODS"]):
            row[m] = "".join(
                MAIN["score"](v, t, rival)
                for v, t in zip(values[:, k], truth, strict=True)
            )
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    rows = list(run(range(27100, 27102) if args.quick else range(27000, 27032)))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for name in SCENES:
        group = [r for r in rows if r["scene"] == name]
        print(
            name,
            "paired hits at 28/30",
            sum(r["R5"][7:9] == "HH" for r in group),
            "any paired hits from 22",
            sum("HH" in r["R5"][4:] for r in group),
            "reports on permanent stop from 18",
            sum(any(c in "CR" for c in r["R5"][2:]) for r in group)
            if name.endswith("stop")
            else "-",
        )
