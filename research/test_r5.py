"""Check source identity, absence labels, decision support and R5 claims."""

import csv
import math
import statistics
import unittest
from collections import Counter
from pathlib import Path

import numpy as np

from campaign.r5.model import support
from campaign.r5.run import cases, estimates, score
from campaign.r5.restart import cases as longer

HERE = Path(__file__).parent / "campaign/r5"


def cohort(name, first, n):
    groups = {}
    with (HERE / name).open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            key = int(row["seed"]), int(row["fs"])
            scene = groups.setdefault(row["scene"], {})
            if key in scene:
                raise ValueError("Duplicate stream")
            scene[key] = row
    expected = {(s, fs) for s in range(first, first + 32) for fs in (10, 25)}
    if len(groups) != n or any(g.keys() != expected for g in groups.values()):
        raise ValueError("Unbalanced cohort")
    return groups


def reports(group, method):
    return sum(bool(set(row[method][2:6]) & set("CR")) for row in group.values())


class R5Test(unittest.TestCase):
    def test_interventions_change_only_the_declared_source(self):
        for fs in (10, 25):
            d = {name: (ref, x) for name, ref, x in cases(26101, fs)}
            ref, x = d["steady"]
            event = ref[0][1]
            before = np.arange(1000 // fs, 26501, 1000 // fs) < event
            np.testing.assert_array_equal(x, d["replacement"][1])
            self.assertEqual(d["replacement"][0][1][2:], (None, ref[0][2]))
            for gap in ("equal", "near", "apart"):
                on = d["on_" + gap][1]
                off = d["off_" + gap][1]
                np.testing.assert_array_equal(on[before], off[before])
                np.testing.assert_allclose(on - off, x - d["hold"][1], atol=2e-7)
            delay = (event + 6000) // (1000 // fs)
            np.testing.assert_array_equal(d["restart"][1][delay:], x[delay:])
            long = {
                name: (truth, signal) for name, _, truth, _, signal in longer(27100, fs)
            }
            for scene in ("resume", "running", "near_resume"):
                self.assertEqual(
                    [v is None for v in long[scene][0]],
                    [False] + [True] * 3 + [False] * 11,
                )
            np.testing.assert_array_equal(
                long["resume"][1][: 20 * fs], long["stop"][1][: 20 * fs]
            )
            self.assertFalse(np.array_equal(long["resume"][1], long["running"][1]))

    def test_blind_tail_and_score(self):
        for fs in (10, 25):
            t = np.arange(5 * fs + 1) / fs
            x = 0.07 * np.sin(2 * np.pi * 0.8 * t) + 0.4
            self.assertEqual(support(t, x, 48), 48)
            self.assertTrue(math.isnan(support(t, x, math.nan)))
            self.assertTrue(math.isnan(support(t, np.full_like(x, 0.2), 48)))
            self.assertTrue(math.isnan(support(t, x[::-1], math.inf)))
            x[-fs // 2 :] += 0.5
            self.assertTrue(math.isnan(support(t, x, 48)))
        self.assertEqual(score(41, 39, 42), "A")
        self.assertEqual(score(41, None, 42), "R")
        self.assertEqual(score(39, None, 42), "C")
        self.assertEqual(score(39, 39, 42), "H")
        self.assertEqual(score(42, 39, 42), "F")
        self.assertEqual(score(math.nan, None, 42), "-")

    def test_snapshot_time_and_no_future_values(self):
        record = "v1,7,14.000,I,31,12.00,0.0200,0.500,121,12.000,48,48,48,48,48,1,1,1,0"
        t = np.arange(1, 151) / 10
        x = 0.3 * np.sin(2 * np.pi * 0.8 * t)

        def estimate(state):
            return estimates(10, x, [(14000, 7, 14050, state)], times=(14000,))

        completed, values = estimate(record)
        self.assertEqual(completed, "Y")
        self.assertTrue(np.isfinite(values).all())
        x[140:] = np.nan
        np.testing.assert_array_equal(estimate(record)[1], values)
        self.assertTrue(np.isnan(estimate("waiting")[1]).all())
        for altered in (
            record.replace("v1,7", "v1,6"),
            record.replace("14.000", "13.900"),
            record.replace("121", "120"),
        ):
            with self.assertRaises(ValueError):
                estimate(altered)

    def test_common_gates_and_paired_cohorts(self):
        for filename, first, n, width in (
            ("streams.csv", 26000, 15, 7),
            ("restart.csv", 27000, 7, 15),
        ):
            data = cohort(filename, first, n)
            for group in data.values():
                for key, row in group.items():
                    event = int(row["event_ms"])
                    self.assertTrue(14200 <= event <= 15800)
                    self.assertEqual(row["event_ms"], data["steady"][key]["event_ms"])
                    self.assertEqual(len(row["completed"]), width)
                    if "status" in row:
                        self.assertEqual(
                            row["status"].translate(str.maketrans("PU", "Y-")),
                            row["completed"],
                        )
                    for i, (gate, e, r2, r4, r5) in enumerate(
                        zip(
                            *(row[m] for m in ("completed", "E", "R2", "R4", "R5")),
                            strict=True,
                        )
                    ):
                        if gate == "-":
                            self.assertEqual((e, r2, r4, r5), ("-",) * 4)
                        self.assertIn(r5, ("-", r4))
                        if r2 == "-":
                            self.assertEqual(r4, "-")
                        if filename == "streams.csv":
                            self.assertEqual(
                                2000 <= 14000 + 2000 * i - event <= 10000, 2 <= i <= 5
                            )
            if filename == "streams.csv":
                self.assertEqual(
                    sum(
                        r["completed"].count("Y")
                        for g in data.values()
                        for r in g.values()
                    ),
                    4413,
                )

    def test_stops_have_incomplete_followup(self):
        data = cohort("streams.csv", 26000, 15)
        for name, prior, early in (
            ("hold", 1, 16),
            ("loud", 16, 14),
            ("colored", 14, 13),
        ):
            group = data[name]
            self.assertEqual(reports(group, "R4"), prior)
            self.assertEqual(reports(group, "R5"), 0)
            self.assertEqual(sum(r["R5"][1] == "C" for r in group.values()), early)
            self.assertTrue(all("-" in r["completed"][2:6] for r in group.values()))
        for name, n in (
            ("off_equal", 50),
            ("off_near", 55),
            ("off_apart", 23),
            ("replacement", 64),
        ):
            self.assertEqual(reports(data[name], "R5"), n)
        for key, row in data["steady"].items():
            for method in ("E", "R2", "R4", "R5"):
                self.assertEqual(
                    data["replacement"][key][method][1:],
                    row[method][1:].translate(str.maketrans("HW", "RC")),
                )
        for scene, before, after in (
            ("steady", 64, 64),
            ("step", 63, 63),
            ("weak", 51, 47),
            ("weak_step", 4, 4),
            ("on_near", 59, 59),
            ("on_apart", 8, 5),
        ):
            self.assertEqual(
                [
                    sum(r[m][2] in "HA" for r in data[scene].values())
                    for m in ("R4", "R5")
                ],
                [before, after],
            )
        self.assertEqual(
            Counter(r["R5"][2] for r in data["weak_step"].values()),
            {"H": 4, "-": 37, "W": 23},
        )
        self.assertTrue(all(r["completed"][5] == "-" for r in data["restart"].values()))

    def test_restart_and_permanent_stop(self):
        data = cohort("restart.csv", 27000, 7)
        for scene, primary, total in (
            ("steady", 62, 64),
            ("resume", 9, 64),
            ("running", 9, 64),
            ("near_resume", 16, 58),
            ("near_steady", 23, 57),
        ):
            group = data[scene]
            self.assertEqual(sum(r["R5"][7:9] == "HH" for r in group.values()), primary)
            self.assertEqual(sum("HH" in r["R5"][4:] for r in group.values()), total)
        group = data["resume"]
        self.assertEqual(
            [sum(r["status"][i] == "P" for r in group.values()) for i in (5, 7, 8, 9)],
            [0, 10, 53, 64],
        )
        times = [22000 + 2000 * j for j in range(11)]
        delays = [
            next(
                at for i, at in enumerate(times[1:]) if row["R5"][4 + i : 6 + i] == "HH"
            )
            - int(row["event_ms"])
            - 6000
            for row in group.values()
        ]
        self.assertEqual(
            (min(delays), statistics.median(delays), max(delays)), (7754, 11007, 13390)
        )
        self.assertTrue(all(r["R5"][-1] == "R" for r in data["near_stop"].values()))
        self.assertTrue(all(set(r["R5"][2:]) == {"-"} for r in data["stop"].values()))
