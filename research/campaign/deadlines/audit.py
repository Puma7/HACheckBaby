"""Score R4 on matched 25 Hz, 10 ms schedules at capture and publication."""

import argparse
import csv
import runpy
from collections import Counter
from functools import lru_cache
from pathlib import Path

BENCH = runpy.run_path(str(Path(__file__).resolve().parents[1] / "bench_parity.py"))
score = BENCH["R5"]["score"]


@lru_cache(maxsize=1)
def references(seed):
    return {scene: ref for scene, ref, _ in BENCH["labelled_cases"](seed, 25)}


def truth(ref, ms):
    for start, end, target, rival in ref:
        if start <= ms < end:
            return target, rival
    raise ValueError("Outside simulated time")


def audit(before, after):
    seen = set()
    baseline = {}
    for old, new in zip(before, after, strict=True):
        if (
            len(old) != 9
            or len(new) != 9
            or old[:6] != new[:6]
            or (old[6] == "waiting") != (new[6] == "waiting")
        ):
            raise ValueError("Unpaired input or changed admission")
        if (new[1], new[4]) != ("25", "10"):
            continue
        identity = tuple(new[:3] + [new[5]])
        if new[3] == "R2" and new[6] == "complete":
            if identity in baseline:
                raise ValueError("Duplicate baseline")
            baseline[identity] = (int(new[7]), new[8].split(",")[-2])
        if new[3] != "R4":
            continue
        key = tuple(new[:6])
        if key in seen:
            raise ValueError("Duplicate observation")
        seen.add(key)
        if new[6] == "waiting":
            continue
        if (
            new[6] != "complete"
            or old[6] not in ("missed", "complete")
            or (old[6] == "complete" and old[8] != new[8])
        ):
            raise ValueError("Lost or changed output")
        seed, _, scene, _, _, tick, _, lag, payload = new
        ref = references(int(seed))[scene]
        start = int(tick) * 2000
        published = start + int(lag)
        ref_lag, r2 = baseline.pop(identity)
        if payload.split(",")[-2] != r2:
            raise ValueError("Different paired R2")
        value = float(payload.split(",")[-1])
        target, rival = truth(ref, start)
        later, other = truth(ref, published)
        yield dict(
            seed=seed,
            scene=scene,
            snapshot_ms=start,
            published_ms=published,
            target=target,
            rival=rival,
            rate=value,
            capture=score(value, target, rival),
            later_target=later,
            publication=score(value, later, other),
            recovered=int(old[6] == "missed"),
            r2_rate=float(r2),
            r2_lag_ms=ref_lag,
            r2_capture=score(float(r2), target, rival),
            r2_target=truth(ref, start + ref_lag)[0],
            r2_publication=score(float(r2), *truth(ref, start + ref_lag)),
        )
    if baseline:
        raise ValueError("Unpaired R2")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument(
        "--out", type=Path, required=True, help="New CSV for previously missed records"
    )
    args = parser.parse_args()
    with args.before.open(newline="") as a, args.after.open(newline="") as b:
        records = list(audit(csv.reader(a), csv.reader(b)))
    if not records:
        raise ValueError("No matching records")
    new = [r for r in records if r["recovered"]]
    for group in (records, new):
        print(
            len(group),
            *(
                Counter(r[k] for r in group)
                for k in ("capture", "publication", "r2_capture", "r2_publication")
            ),
        )
    for key, target in (
        ("r2_publication", "r2_target"),
        ("capture", "target"),
        ("publication", "later_target"),
    ):
        print(key, "no target", sum(r[target] is None for r in records))
        for scenes in (
            ("step", "weak_step", "mixed"),
            (
                "hold",
                "loud",
                "colored",
                "restart",
                "off_equal",
                "off_near",
                "off_apart",
                "replacement",
            ),
        ):
            print(
                key,
                scenes,
                Counter(
                    r[key]
                    for r in records
                    if r["scene"] in scenes and r["snapshot_ms"] == 16000
                ),
            )
    with args.out.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(new)


if __name__ == "__main__":
    main()
