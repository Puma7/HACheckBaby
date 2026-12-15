"""Make one synthetic capture with known losses, state reuse and transport delays."""

import argparse
import csv
import runpy
from pathlib import Path

MAIN = runpy.run_path(str(Path(__file__).with_name("run.py")))


def write(folder, filename, header, data):
    with (folder / filename).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(data)


def example(folder):
    folder.mkdir(parents=True, exist_ok=False)
    ref, x = next(
        (ref, x) for name, ref, x in MAIN["cases"](26100, 10) if name == "off_equal"
    )
    capture = next(MAIN["adapter"]([(10, x)]))
    ticks = []
    arrivals = []
    for at, ident, published, state in capture:
        if ident == 5:
            continue  # deliberately missing heartbeat
        if ident == 6:
            published, state = capture[3][2:]  # old controller snapshot
        if state == "waiting":
            published = ""
        ticks.append((at, ident, at, published, state))
        if ident in (6, 7):
            continue  # stale snapshot, then a transport loss
        if state == "waiting":
            arrivals.append((at + 120, state))
            continue
        arrivals.append((published + (2400 if ident == 8 else 80), state))
        if ident == 9:
            arrivals.append((published + 100, state))
    write(
        folder,
        "sync.csv",
        ["controller_ms", "bench_ms"],
        [(0, 0), (13000, 13000), (27000, 27000)],
    )
    write(
        folder,
        "reference.csv",
        ["start_ms", "end_ms", "target_cpm", "rival_cpm"],
        [
            (start, end, target if target is not None else "none", rival)
            for start, end, target, rival in ref
        ],
    )
    write(
        folder,
        "ticks.csv",
        ["at_ms", "id", "controller_ms", "published_ms", "state"],
        ticks,
    )
    write(folder, "arrivals.csv", ["received_ms", "state"], sorted(arrivals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    example(parser.parse_args().out)
