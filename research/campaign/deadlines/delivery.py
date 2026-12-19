"""Rescore synthetic alpha.5 windows at publication and after assumed delivery lag."""

import argparse
import csv
import hashlib
import io
import math
import runpy
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ALPHA5 = "f3fe00706e8aa1a2496850d7a47e540a10ff2cf2"
LOGS = {
    "replication-alpha5.csv": "f34bdb01f800de7d5f1395952b3b055d1d874ed4de3fee4ad9d4b22ada425f16",
    "extra-alpha5.csv": "e65ff6644181afd1890d700fd572cd8b02bd4565b2cd618e427dacd7f5f2ddb1",
}


def archived(path):
    with ZipFile(path) as archive:
        for name, digest in LOGS.items():
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Unexpected alpha.5 log: {name}")
            yield from csv.reader(io.StringIO(data.decode("utf-8")))


def replay():
    # Keep the entire build (including adapter and runner) pinned to alpha.5.
    source = subprocess.check_output(
        [
            "git",
            "archive",
            "--format=zip",
            ALPHA5,
            "research",
            "esphome/components",
            "esphome/tests/stubs",
        ],
        cwd=ROOT,
    )
    with tempfile.TemporaryDirectory() as work:
        with ZipFile(io.BytesIO(source)) as archive:
            archive.extractall(work)
        runner = Path(work) / "research/campaign/deadlines/run.py"
        detail = Path(work) / "replication.csv"
        subprocess.run(
            [sys.executable, runner, "--replication", "--detail", detail],
            check=True,
            cwd=work,
        )
        with detail.open(newline="") as stream:
            yield from csv.reader(stream)
        run = runpy.run_path(str(runner))
        trials = [
            (seed, 25, name, x)
            for seed in range(45000, 45064)
            for name, x in run["BENCH"]["cases"](seed, 25)
        ]
        for row in run["validate"](trials, run["replay"](trials)):
            yield list(map(str, row))


def summarize(rows):
    audit = runpy.run_path(str(HERE / "audit.py"))
    counts = defaultdict(Counter)
    seen = set()
    for seed, fs, name, mode, gap, ident, state, lag, payload in rows:
        if fs != "25":
            continue
        key = (int(seed), name, mode, int(gap), int(ident))
        if key in seen or state not in ("waiting", "complete"):
            raise ValueError(f"Duplicate or unfinished tick {key}")
        seen.add(key)
        if state == "waiting":
            continue
        lag = int(lag)
        if not 0 < lag < 2000 or lag % int(gap):
            raise ValueError("Invalid publication time")
        ref = audit["references"](int(seed))[name]
        start = int(ident) * 2000
        active = audit["truth"](ref, start)[0] is not None
        value = float(payload.split(",")[-2 if mode == "R2" else -1])
        reported = math.isfinite(value)
        for delay in (0, 500):
            target, rival = audit["truth"](ref, start + lag + delay)
            score = audit["score"](value, target, rival)
            c = counts[mode, int(gap), delay]
            c["complete"] += 1
            c["reported"] += reported
            c["target_off"] += target is None
            c["report_while_off"] += reported and target is None
            c["active_to_off_report"] += reported and active and target is None
            c["target_only_match"] += score == "H"
            if start == 16000 and name in ("hold", "loud", "colored"):
                c["stop_windows"] += 1
                c["stop_reports"] += reported
            if start == 16000 and name in ("step", "weak_step", "mixed"):
                c["step_windows"] += 1
                c["step_matches"] += score == "H"
    if len(seen) != 96 * 18 * 6 * 6 or len(counts) != 12:
        raise ValueError("Incomplete set of 25 Hz schedules")
    for (mode, gap, delay), c in sorted(counts.items()):
        yield dict(mode=mode, gap_ms=gap, assumed_delay_ms=delay, **c)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--archive", type=Path, help="Local CheckBaby-Alpha5-Pruefdaten.zip"
    )
    source.add_argument(
        "--replay",
        action="store_true",
        help="Rebuild both synthetic cohorts from the alpha.5 Git revision",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    stats = list(summarize(replay() if args.replay else archived(args.archive)))
    with args.out.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=stats[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(stats)


if __name__ == "__main__":
    main()
