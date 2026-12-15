"""Trace reported loud-stop controls back to the R4 early-fit fallback."""

import csv
import math
import runpy
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAIN = runpy.run_path(str(HERE / "run.py"))
SOURCE = MAIN["SOURCE"]
reference = runpy.run_path(str(HERE / "model.py"))["reference"]


def audit():
    with (HERE / "streams.csv").open(newline="", encoding="utf-8") as file:
        recorded = {
            (int(r["seed"]), int(r["fs"])): r
            for r in csv.DictReader(file)
            if r["scene"] == "loud"
        }
    trials = [
        (age, s)
        for age, _, s in MAIN["DATA"]["samples"](range(21000, 21032))
        if s.scene == "loud"
    ]
    ages = MAIN["AGES"]
    lines = SOURCE["native"](
        [s for age, s in trials if age == ages[-1]],
        checkpoints=lambda fs: (round(12.4 * fs) + 1, round(0.4 * fs)),
    )
    counts = Counter()
    for (age, s), line in zip(trials, lines, strict=True):
        n, rates = SOURCE["accepted_suffix"](s, line)
        row = recorded[s.seed, s.fs]
        k = ages.index(age)
        if bool(n) != (row["native"][k] == "Y"):
            raise ValueError("Native decision differs")
        if not n:
            continue
        t, x = s.time[-n:], s.x[-n:].astype(float)
        prior, e = rates[0], rates[4]
        r2 = MAIN["R3"]["R2"]["estimate"](t, x, prior, e)[-1]
        step = MAIN["R3"]["piecewise"](t, x, prior, r2)
        out = MAIN["compete"](t, x, prior, step)
        for key, value in (("competition", out), ("piecewise", step)):
            if MAIN["score"](value, math.nan, math.nan) != row[key][k]:
                raise ValueError(f"{key} decision differs")
        if math.isfinite(out):
            counts[age, "reports"] += 1
            if t[-1] - t[0] < 7 or n < 56:
                counts[age, "short"] += 1
            elif reference(t - t[-1], x, prior) is None:
                if out != step:
                    raise ValueError("Unexpected change without early fit")
                counts[age, "failed"] += 1
    return counts


if __name__ == "__main__":
    result = audit()
    print("seconds reports short failed_fit")
    for age in MAIN["AGES"]:
        print(age, *(result[age, key] for key in ("reports", "short", "failed")))
    if (result[2.4, "reports"], result[2.4, "failed"]) != (42, 41):
        raise SystemExit("Late fallback evidence changed")
