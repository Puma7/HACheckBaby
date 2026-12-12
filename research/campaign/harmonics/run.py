"""Replay deterministic oscillators via the real C++ UART/DSP path."""

import argparse
from collections import Counter
import csv
from itertools import product
import math
import os
from pathlib import Path
import subprocess
import tempfile
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
HEADERS = HERE.parents[2] / "esphome/components/checkbaby_mr60bha2"
PATHS = ("mixed", "separate", "leaky")
TOLERANCE_HZ = 0.020
GRID_EPSILON_HZ = 1e-5
OUTCOMES = ("withheld", "hit", "coincident", "harmonic_false", "other_false")
COUNTS = (
    "trials", "primary_rejected", "primary_wrong", *OUTCOMES,
    "veto_hit", "veto_coincident", "veto_false",
)


class Case(NamedTuple):
    fs_hz: int
    order: int
    delta_mhz: int
    secondary_pct: int
    harmonic_pct: int
    channel: str


def cases():
    for fs in (10, 20):
        yield Case(fs, 0, 0, 0, 0, "mixed")  # Flat input.
        for path in PATHS[:2]:
            yield Case(fs, 0, 0, 28, 0, path)  # Secondary only.
        for order in (2, 3, 4):
            yield Case(fs, order, 0, 0, 0, "mixed")  # Fundamental only.
            for path in PATHS:
                yield Case(fs, order, 0, 0, 20, path)  # No independent secondary.
            for delta, strength, harmonic in product(
                (-180, -50, 0, 50, 180), (2, 8, 28), (0, 20)
            ):
                for path in PATHS if harmonic else PATHS[:2]:
                    yield Case(fs, order, delta, strength, harmonic, path)


def schedule(quick):
    for case in cases():
        if case.order == 0:
            yield case, 2160, 0
            continue
        centres = (2160,) if quick else (2160, 2520)
        phases = (0, 4) if quick else range(8)
        for centre, phase in product(centres, phases):
            yield case, centre, phase


def replay(trials):
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    command = [compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror"]
    if os.name == "nt" and "clang" in Path(compiler).name:
        command.append("-fuse-ld=lld")
    batch = "".join(
        " ".join(map(str, (*case[:-1], PATHS.index(case.channel), centre, phase))) + "\n"
        for case, centre, phase in trials
    )
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / ("replay.exe" if os.name == "nt" else "replay")
        subprocess.run(
            [*command, "-I", HEADERS, HERE / "replay.cpp", "-o", exe], check=True
        )
        return subprocess.check_output([exe], input=batch, text=True).splitlines()


def matches(estimate, truth):
    # Firmware adds the grid step repeatedly in float32. Include nominal
    # boundary bins even if they drift a few microhertz during the sweep.
    return abs(estimate - truth) <= TOLERANCE_HZ + GRID_EPSILON_HZ


def outcome(case, centre, estimate):
    if math.isnan(estimate):
        return "withheld"
    target = (centre + case.delta_mhz) / 1000
    if case.secondary_pct and matches(estimate, target):
        return "hit" if case.delta_mhz else "coincident"
    if matches(estimate, centre / 1000):
        return "harmonic_false"
    return "other_false"


def aggregate(trials, outputs):
    rows = {}
    for (case, centre, _), line in zip(trials, outputs, strict=True):
        primary, estimate, fine = map(float, line.split())
        counts = rows.setdefault(case, Counter())
        counts["trials"] += 1
        if math.isnan(primary):
            counts["primary_rejected"] += 1
        elif not case.order or not matches(primary, centre / (1000 * case.order)):
            counts["primary_wrong"] += 1
        label = outcome(case, centre, estimate)
        counts[label] += 1
        # Counterfactual using public output only, with no access to the
        # injected frequency or to the internal refined secondary peak.
        if math.isfinite(estimate):
            nearest = math.floor(estimate / fine + 0.5)
            if nearest >= 2 and abs(estimate - nearest * fine) <= 1 / 12:
                counts["veto_false" if label.endswith("_false") else f"veto_{label}"] += 1
    return rows


def verify(rows, quick):
    # These are deterministic engineering controls. Do not require a leak to
    # produce a false estimate, so a future estimator can improve on this run.
    for sign in (-1, 1):
        if not matches(2.21 + sign * 0.020001, 2.21) or matches(2.21 + sign * 0.021, 2.21):
            raise AssertionError("nominal 20 mHz boundary classified incorrectly")
    if len(rows) != 480:
        raise AssertionError("incomplete case matrix")
    for case, counts in rows.items():
        n = counts["trials"]
        if n != (1 if not case.order else 2 if quick else 16):
            raise AssertionError((case, "incorrect trial count", counts))
        if sum(counts[key] for key in OUTCOMES) != n:
            raise AssertionError((case, "outcome accounting", counts))
        if (
            counts["veto_hit"] > counts["hit"]
            or counts["veto_coincident"] > counts["coincident"]
            or counts["veto_false"] > counts["harmonic_false"] + counts["other_false"]
        ):
            raise AssertionError((case, "veto accounting", counts))
        if not case.order and counts["primary_rejected"] != n:
            raise AssertionError((case, "primary on negative control", counts))
        if not case.secondary_pct and case.channel != "leaky" and counts["withheld"] != n:
            raise AssertionError((case, "secondary on clean negative control", counts))
        if case.channel == "mixed" and case.delta_mhz == 0 and counts["withheld"] != n:
            raise AssertionError((case, "mixed harmonic accepted", counts))
        if case.channel == "separate" and case.secondary_pct == 28 and abs(case.delta_mhz) == 180:
            if counts["hit"] != n:
                raise AssertionError((case, "clean strong secondary lost", counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="two phase pairs at one centre")
    parser.add_argument("--out", type=Path, help="write the aggregate CSV here")
    args = parser.parse_args()
    trials = list(schedule(args.quick))
    rows = aggregate(trials, replay(trials))
    verify(rows, args.quick)
    if args.out:
        with args.out.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow((*Case._fields, *COUNTS))
            for case, counts in rows.items():
                writer.writerow((*case, *(counts[k] for k in COUNTS)))
    print(f"{len(trials)} synthetic windows, {len(rows)} groups, controls passed")
    for path in PATHS:
        for label, present in (("absent", False), ("present", True)):
            total = Counter()
            for case, counts in rows.items():
                if case.order and path == case.channel and bool(case.secondary_pct) == present:
                    total.update(counts)
            print(path, label, *(f"{k}={total[k]}" for k in COUNTS))


if __name__ == "__main__":
    main()
