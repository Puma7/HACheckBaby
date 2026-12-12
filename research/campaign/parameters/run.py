"""Replay a fixed parameter grid through CheckBaby's embedded C++ estimators."""

import argparse
import csv
import io
import itertools
import math
import os
import statistics
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADERS = HERE.parents[2] / "esphome" / "components" / "checkbaby_mr60bha2"
SPLITS = {"dev": (1000, 16), "eval": (4000, 32)}
GRID = list(itertools.product((6, 9, 12), (0.01, 0.02, 0.04), (0.25, 0.50, 0.95)))
DEFAULT = (12, 0.02, 0.50)
SHORT_WIDE = (6, 0.04, 0.50)
TARGETS = ("offgrid", "jitter", "linear", "reversal", "neighbor", "cancel")
CONTROLS = ("noise", "stop", "impostor")
SCENES = TARGETS + CONTROLS
TOLERANCE = 2.0


def build(path):
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    command = [compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror"]
    if os.name == "nt" and "clang" in Path(compiler).name:
        command.append("-fuse-ld=lld")
    command.extend(["-I", HEADERS, HERE / "replay.cpp", "-o", path])
    subprocess.run(command, check=True)


def collect(exe, first, count):
    cmd = [exe, str(first), str(count)]
    stdout = subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE).stdout
    traces = {}
    for fields in csv.reader(io.StringIO(stdout)):
        seed, fs, scene, truth, window, radius, gate, *values = fields
        key = (int(seed), int(fs), scene)
        cfg = (int(window), float(radius), float(gate))
        trace = traces.setdefault(key, {})
        if cfg in trace or len(values) != 5:
            raise ValueError(f"Duplicate or malformed observation at {key}, {cfg}")
        if (scene in TARGETS) != math.isfinite(float(truth)):
            raise ValueError(f"Invalid target at {key}")
        if "truth" in trace and trace["truth"] != truth:
            raise ValueError(f"Truth changed with parameters at {key}")
        trace["truth"] = truth
        trace[cfg] = tuple(values)
    keys = set(itertools.product(range(first, first + count), (10, 25), SCENES))
    if traces.keys() != keys:
        raise ValueError("Incomplete or unexpected seed, scene or sampling rate")
    for (seed, fs, scene), trace in traces.items():
        if trace.keys() != set(GRID) | {"truth"}:
            raise ValueError("Incomplete parameter grid")
        for cfg in GRID:
            if scene == "impostor" and trace[cfg] != traces[seed, fs, "jitter"][cfg]:
                raise ValueError("Estimator distinguished identical stimuli")
            if scene == "noise" and any(math.isfinite(float(v)) for v in trace[cfg]):
                raise ValueError("Unexpected estimate on pure low-amplitude noise")
    return traces


def summary(traces, scene, cfg, k):
    errors, deltas = [], []
    targets = controls = control_out = gained = lost = within = 0
    for (_, _, name), trace in traces.items():
        if scene not in ("all", name):
            continue
        value = float(trace[cfg][k])
        if name in CONTROLS:
            controls += 1
            control_out += math.isfinite(value)
            continue
        targets += 1
        truth = float(trace["truth"])
        error = abs(truth - value)
        reference = abs(truth - float(trace[DEFAULT][k]))
        hit = error <= TOLERANCE
        baseline_hit = reference <= TOLERANCE
        within += hit
        gained += hit and not baseline_hit
        lost += baseline_hit and not hit
        if math.isfinite(error):
            errors.append(error)
            if math.isfinite(reference):
                deltas.append(error - reference)
    errors.sort()
    return {
        "targets": targets,
        "reported": len(errors),
        "within2": within,
        "mae": round(statistics.mean(errors), 4) if errors else "",
        "p95": round(errors[math.ceil(0.95 * len(errors)) - 1], 4) if errors else "",
        "paired": len(deltas),
        "delta_mae": round(statistics.mean(deltas), 4) if deltas else "",
        "gained": gained,
        "lost": lost,
        "controls": controls,
        "control_out": control_out,
    }


def rows(split, traces):
    for cfg in GRID:
        for k, method in enumerate("ABCDE"):
            detail = cfg == DEFAULT or (cfg == SHORT_WIDE and k >= 2)
            for scene in (("all",) + SCENES if detail else ("all",)):
                scores = summary(traces, scene, cfg, k)
                if scene == "all" and not scores["reported"] and cfg == DEFAULT:
                    raise ValueError(f"No {method} estimates at defaults")
                row = {
                    "split": split,
                    "scene": scene,
                    "window_s": cfg[0],
                    "radius_hz": cfg[1],
                    "min_fit": cfg[2],
                    "method": method,
                    **scores,
                }
                if scene == "all" and detail:
                    print(
                        f"{split} {cfg} {method}: within 2/min "
                        f"{scores['within2']}/{scores['targets']}, "
                        f"reported {scores['reported']}, MAE {scores['mae']}, "
                        f"controls {scores['control_out']}/{scores['controls']}"
                    )
                yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="four separate smoke seeds")
    mode.add_argument("--split", choices=("both", *SPLITS), default="both")
    parser.add_argument("--out", type=Path, help="new aggregate CSV file")
    args = parser.parse_args()
    output = []
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / ("replay.exe" if os.name == "nt" else "replay")
        build(exe)
        splits = {"smoke": (100, 4)} if args.quick else SPLITS
        for split, (first, count) in splits.items():
            if args.split in ("both", split):
                traces = collect(exe, first, count)
                output.extend(rows(split, traces))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as file:
            csv_out = csv.DictWriter(
                file, fieldnames=output[0].keys(), lineterminator="\n"
            )
            csv_out.writeheader()
            csv_out.writerows(output)


if __name__ == "__main__":
    main()
