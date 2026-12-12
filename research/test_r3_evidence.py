"""Recalculate the R3 conclusions from disjoint groups, outside the runners."""

import csv
import unittest
from pathlib import Path

HERE = Path(__file__).parent / "campaign"


def table(filename, keys=("scene", "method")):
    with (HERE / filename).open(encoding="utf-8", newline="") as stream:
        index = {}
        for row in csv.DictReader(stream):
            key = tuple(row.pop(field) for field in keys)
            if key in index:
                raise ValueError(f"Duplicated {key}")
            index[key] = {k: float(v) for k, v in row.items() if v}
        return index


class EvidenceR3Test(unittest.TestCase):
    def test_replication_and_change_points(self):
        rows = table("r3/summary.csv", ("series", "group", "method"))
        for (_, _, method), row in rows.items():
            n = row["native_rejected"] + row["withheld_after_gate"] + row["reported"]
            self.assertEqual(n, row["windows"])
            if "within2" in row:
                self.assertEqual(row["within2"] + row["wrong"], row["reported"])
        for method in ("E", "adaptive", "piecewise"):
            totals = rows["replication", "targets", method]
            rest = rows["replication", "without_step_reversal", method]
            recent = rows["timing", "recent", method]
            for field in ("windows", "within2", "wrong", "reported"):
                excluded = sum(
                    rows["replication", name, method][field]
                    for name in ("step", "reversal")
                )
                self.assertEqual(totals[field] - excluded, rest[field])
                actual = sum(
                    rows["timing", f"age_{k}", method][field]
                    for k in (0.2, 0.4, 0.6, 0.8, 1.2)
                )
                self.assertEqual(actual, recent[field])
            self.assertEqual(
                (totals["windows"], rest["windows"], recent["windows"]),
                (3840, 3200, 640),
            )
        self.assertGreater(rows["replication", "targets", "adaptive"]["lo95_E"], 0)
        reduced = rows["replication", "without_step_reversal", "adaptive"]
        self.assertLess(reduced["lo95_E"], 0)
        self.assertGreater(reduced["hi95_E"], 0)
        for group, expected in {
            "recent": (0, 36, 370),
            "age_0.4": (0, 0, 42),
            "slip": (64, 2, 0),
        }.items():
            counts = tuple(
                rows["timing", group, m]["within2"]
                for m in ("E", "adaptive", "piecewise")
            )
            self.assertEqual(counts, expected)
        for scene in ("gain", "gradual", "slip"):
            row = rows["timing", scene, "piecewise"]
            self.assertLessEqual(
                row["lost_adaptive"] - row["gained_adaptive"], 0.05 * row["windows"]
            )

    def test_slips_and_low_amplitude_failures(self):
        shifts = table("r3/slip.csv")
        for method in ("adaptive", "piecewise", "offset_test"):
            self.assertEqual(shifts["stop", method]["reported"], 75)
            self.assertEqual(shifts["stop", method]["windows"], 144)
        slip = shifts["slip", "offset_test"]
        self.assertLess(slip["within2"], 0.8 * slip["windows"])
        self.assertEqual((slip["within2"], slip["windows"]), (83, 144))
        for scene in {k[0] for k in shifts}:
            self.assertEqual(
                shifts[scene, "piecewise"]["reported"],
                shifts[scene, "offset_test"]["reported"],
            )
        weak = table("faint/summary.csv")
        for scene in ("weak", "drop"):
            self.assertLess(
                weak[scene, "veto"]["within2"], 0.9 * weak[scene, "adaptive"]["within2"]
            )
        self.assertEqual(weak["step_drop", "veto"]["within2"], 0)
        self.assertEqual(weak["step_drop", "veto"]["lost"], 6)
        for row in weak.values():
            self.assertEqual(row["reported"] + row["withheld"], row["windows"])

    def test_paired_stop_times_and_noise(self):
        rows = table("r3/stops.csv", ("scene", "age", "fs", "method"))
        self.assertEqual(len(rows), 240)
        for (scene, age, fs, method), row in rows.items():
            self.assertEqual(row["windows"], 32)
            ref = rows[scene, age, fs, "piecewise"]
            if method == "floor":
                self.assertLessEqual(row["reported"], ref["reported"])
                if "within2" in row:
                    hits = row["within2"] + row["lost_vs_step"]
                    self.assertEqual(hits, ref["within2"])
            if method == "adaptive":
                self.assertEqual(row["reported"], ref["reported"])

        def combined(scene, method, field):
            return [
                sum(rows[scene, age, fs, method][field] for fs in ("10", "25"))
                for age in ("0.4", "0.6", "0.8", "1.0", "1.2")
            ]

        self.assertEqual(
            combined("stop", "adaptive", "reported"), [64, 64, 59, 0, 0]
        )
        self.assertEqual(combined("stop", "floor", "reported"), [3, 1, 1, 0, 0])
        self.assertEqual(
            combined("loud", "floor", "reported"), [53, 50, 50, 45, 44]
        )
        self.assertGreater(rows["impulse", "0.6", "10", "floor"]["reported"], 1.6)
        ref = rows["weak", "0.6", "10", "piecewise"]["within2"]
        self.assertLess(rows["weak", "0.6", "10", "floor"]["within2"], 0.9 * ref)
        self.assertEqual(sum(combined("step", "floor", "lost_vs_step")), 0)

    def test_aliases_and_fallback(self):
        mixture = table("interference/summary.csv")
        for row in mixture.values():
            self.assertEqual(
                sum(row[k] for k in ("native_rejected", "method_withheld", "reported")),
                row["windows"],
            )
            self.assertEqual(
                sum(
                    row[k]
                    for k in ("target_only", "rival_only", "ambiguous", "neither")
                ),
                row["reported"],
            )
        stops = [
            v
            for (s, m), v in mixture.items()
            if s.startswith("stop_") and s != "stop_alone" and m == "strict"
        ]
        self.assertEqual(
            [
                sum(r[k] for r in stops)
                for k in ("windows", "absent_reports", "reused_E")
            ],
            [288, 129, 121],
        )
        fit = table("interference/center.csv")
        for method, expected in (("adaptive", 40), ("E", 44)):
            cells = [f"wide_{noise}_static" for noise in ("low", "high")]
            before = sum(fit[x + "_raw", method]["doubled"] for x in cells)
            after = sum(fit[x + "_centered", method]["double_to_hit"] for x in cells)
            self.assertEqual((before, after), (expected, expected))
        self.assertEqual(fit["short_high_direct_centered", "adaptive"]["lost_hits"], 44)

    def test_cpp_comparison_counts_only_shared_outputs(self):
        ports = table("c6/parity.csv", ("scene", "fs"))
        fields = (
            "windows",
            "native_accepted",
            "shared",
            "report_mismatch",
            "outside_tolerance",
        )
        self.assertEqual(
            [sum(r[k] for r in ports.values()) for k in fields], [1536, 1155, 942, 0, 0]
        )
        self.assertEqual(
            sum(r["cpp_reports"] for (s, _), r in ports.items() if s == "stop_impulse"),
            12,
        )
