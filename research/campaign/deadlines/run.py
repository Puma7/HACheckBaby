"""Replay the actual C++ adapter with a finite number of loop passes per tick."""

import argparse
import csv
import hashlib
import os
import runpy
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BENCH = runpy.run_path(str(HERE.parent / "bench_parity.py"))
DECODE = BENCH["R5"]["decode"]
# The complete alpha.3 tree is identical in local and remote history.
BASE = "49a7210245d6247cf3a70aaffbb020d9e59d2af1"
ALPHA4 = "1b866da4841cc7d74dfe7fbcd3c468ba5d61bd1d"
CASES = ("steady", "step", "weak_step", "hold", "off_near", "loud", "slip", "mixed")
SCHEDULES = [(m, g) for m in ("R2", "R4") for g in (1, 5, 10)]


def replay(trials, baseline=False, *, alpha4=False, steps=8):
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    src = ROOT / "esphome/components/checkbaby_mr60bha2"
    with tempfile.TemporaryDirectory(prefix="radar-build-") as work:
        tmp = Path(work)
        if baseline or alpha4:
            revision = ALPHA4 if alpha4 else BASE
            for file in (
                "adaptive_lab.h",
                "research.h",
                "mr60bha2_dsp.h",
                "checkbaby_mr60bha2.cpp",
                "checkbaby_mr60bha2.h",
            ):
                path = (src / file).relative_to(ROOT).as_posix()
                (tmp / file).write_bytes(
                    subprocess.check_output(
                        ["git", "show", f"{revision}:{path}"], cwd=ROOT
                    )
                )
            src = tmp
        adapter = src / "checkbaby_mr60bha2.cpp"
        if steps != 8:
            # Stress only a disposable copy. Keep the actual time and UART guards.
            code = adapter.read_bytes()
            anchor = b"i < 8 && !this->available()"
            if code.count(anchor) != 1:
                raise ValueError("Unexpected adapter step limit")
            adapter = tmp / "limited.cpp"
            adapter.write_bytes(
                code.replace(anchor, anchor.replace(b"8", str(steps).encode()))
            )
        exe = tmp / ("runner.exe" if os.name == "nt" else "runner")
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
                HERE / "runner.cpp",
                adapter,
                "-o",
                exe,
            ],
            check=True,
        )
        data = "".join(
            f"{fs} " + " ".join(f"{v:.9g}" for v in x[: 26 * fs]) + "\n"
            for _, fs, _, x in trials
        )
        return subprocess.run(
            [exe], input=data, text=True, stdout=subprocess.PIPE, check=True
        ).stdout.splitlines()


def validate(trials, lines):
    rows = []
    it = iter(lines)
    for seed, fs, name, _ in trials:
        accepted = {}
        values = {}
        for mode, gap in SCHEDULES:
            for ident in range(7, 13):
                m, g, index, state = next(it).split(" ")
                if (m, int(g), int(index)) != (mode, gap, ident):
                    raise ValueError("Missing or reordered tick")
                start = ident * 2000
                lag = None
                payload = ""
                if state not in ("waiting", "missed", "cancelled"):
                    fields = state.split(",")
                    config, rates = DECODE(fields)
                    lag = int(fields[22]) - start
                    if (
                        config != ("I", 49 if mode == "R2" else 113, 12, 0.02, 0.5)
                        or int(fields[1]) != ident
                        or float(fields[2]) * 1000 != start
                        or int(fields[21]) != start
                        or not 0 < lag < 2000
                        or lag % gap
                    ):
                        raise ValueError("Stale or misaligned record")
                    for i in (0, 4, 5, 6) if mode == "R4" else (0, 4, 5):
                        if values.setdefault((ident, i), rates[i]) != rates[i]:
                            raise ValueError(
                                "Schedule changed an estimate or withholding decision"
                            )
                    payload = ",".join(fields[10:15] + fields[19:21])
                    state = "complete"
                if accepted.setdefault(ident, state != "waiting") != (
                    state != "waiting"
                ):
                    raise ValueError("Changed input eligibility")
                rows.append((seed, fs, name, mode, gap, ident, state, lag, payload))
    if next(it, None) is not None:
        raise ValueError("Extra tick")
    return rows


def compare(original, rows):
    pairs = recovered = slower = 0
    for old, new in zip(original, rows, strict=True):
        if old[:6] != list(map(str, new[:6])) or (old[6] == "waiting") != (
            new[6] == "waiting"
        ):
            raise ValueError("Unpaired input or changed admission")
        if old[6] == "complete":
            if new[6] != "complete" or new[8] != old[8]:
                raise ValueError(f"Changed output or lost completion at {old[:6]}")
            pairs += 1
            slower += int(old[7]) < new[7]
        elif old[6] == "missed" and new[6] == "complete":
            recovered += 1
    if not pairs:
        raise ValueError("No matching records")
    print("Matching records", pairs, "recovered", recovered, "slower", slower)


def summary(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row[1], row[3], row[4]].append(row)
    for (fs, mode, gap), items in sorted(groups.items()):
        counts = Counter(r[6] for r in items)
        delays = sorted(r[7] for r in items if r[7] is not None)
        yield dict(
            fs=fs,
            mode=mode,
            gap_ms=gap,
            ticks=len(items),
            waiting=counts["waiting"],
            completed=counts["complete"],
            missed=counts["missed"],
            cancelled=counts["cancelled"],
            by_500ms=sum(v <= 500 for v in delays),
            max_ms=max(delays, default=""),
            reports=sum(
                r[-1].split(",")[-1 if mode == "R4" else -2].lower()
                not in ("nan", "-nan")
                for r in items
                if r[-1]
            ),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    version = parser.add_mutually_exclusive_group()
    version.add_argument(
        "--alpha4", action="store_true", help="Compile the alpha.4 adapter from Git"
    )
    version.add_argument(
        "--baseline", action="store_true", help="Compile the alpha.3 tree from Git"
    )
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--quick", action="store_true")
    subset.add_argument("--holdout", action="store_true")
    subset.add_argument(
        "--replication", action="store_true", help="32 fresh seeds across all 18 scenes"
    )
    parser.add_argument(
        "--compare",
        type=Path,
        help="Check against baseline --detail from the same seeds",
    )
    parser.add_argument(
        "--steps",
        type=int,
        choices=(6, 7, 8),
        default=8,
        help="Host stress test only. Cap steps per loop in a temporary build.",
    )
    parser.add_argument("--out", type=Path)
    parser.add_argument("--detail", type=Path)
    args = parser.parse_args()
    trials = [
        (seed, fs, name, x)
        for seed in (
            range(44000, 44032)
            if args.replication
            else range(43000, 43016)
            if args.holdout
            else range(42000, 42001 if args.quick else 42008)
        )
        for fs in (10, 25)
        for name, x in BENCH["cases"](seed, fs)
        if args.replication or name in CASES
    ]
    rows = validate(
        trials, replay(trials, args.baseline, alpha4=args.alpha4, steps=args.steps)
    )
    if args.compare:
        with args.compare.open(encoding="utf-8", newline="") as stream:
            compare(csv.reader(stream), rows)
    stats = list(summary(rows))
    for group in stats:
        print(*group.values())
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=stats[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(stats)
    if args.detail:
        with args.detail.open("x", encoding="utf-8", newline="") as file:
            csv.writer(file, lineterminator="\n").writerows(rows)
    print("Record digest", hashlib.sha256(repr(rows).encode()).hexdigest())


if __name__ == "__main__":
    main()
