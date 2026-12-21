"""Synthetic controls for the offline two-source scorer."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from source_metrics import OUTCOMES, compare

FIXTURES = Path(__file__).parent / "fixtures"


class SourceMetricsTest(unittest.TestCase):
    def replay(self, intervals, readings, tick=1000, **options):
        with TemporaryDirectory() as work:
            reference = Path(work) / "reference.csv"
            observed = Path(work) / "observed.csv"
            reference.write_text(
                "start_ms,end_ms,target_cpm,rival_cpm\n" + intervals, encoding="utf-8"
            )
            observed.write_text("at_ms,rate_cpm\n" + readings, encoding="utf-8")
            return compare(reference, observed, tick, **options)

    def test_synthetic_capture(self):
        files = FIXTURES / "source_reference.csv", FIXTURES / "source_observed.csv"
        result = compare(*files, 2000, rival_harmonics=True)
        self.assertEqual(
            result["totals"],
            dict(
                expected=9,
                matched=1,
                rival=2,
                rival_harmonic=1,
                ambiguous=2,
                neither=1,
                withheld=1,
                missing=1,
            ),
        )
        for segment in result["intervals"]:
            counts = segment["counts"]
            self.assertEqual(sum(counts[k] for k in OUTCOMES), counts["expected"])
        self.assertEqual(result["intervals"][2]["counts"]["rival_harmonic"], 1)
        self.assertEqual(result["intervals"][-1]["counts"]["missing"], 1)
        ordinary = compare(*files, 2000)["totals"]
        self.assertEqual(ordinary["matched"], 3)
        self.assertEqual(ordinary["neither"], 2)

    def test_exact_decimal_tolerance_and_coincident_sources(self):
        counts = self.replay(
            "0,4000,41.1,45.1\n4000,5000,44,44",
            "0,39.1\n1000,43.1\n2000,43.10001\n3000,39.09999\n4000,44",
        )["totals"]
        self.assertEqual(counts["matched"], 1)
        self.assertEqual(counts["ambiguous"], 2)
        self.assertEqual(counts["rival"], 1)
        self.assertEqual(counts["neither"], 1)

    def test_harmonic_orders_and_stopped_target(self):
        counts = self.replay(
            "0,4000,none,30",
            "0,60\n1000,88\n2000,122\n3000,150",
            rival_harmonics=True,
        )["totals"]
        self.assertEqual(counts["rival_harmonic"], 3)
        self.assertEqual(counts["neither"], 1)
        self.assertEqual(counts["matched"], 0)

    def test_interval_edges_and_missing_ticks(self):
        intervals = "0,1200,36,none\n1200,2000,none,none\n2000,3001,none,36"
        data = self.replay(intervals, "2000,36")
        expected = [s["counts"]["expected"] for s in data["intervals"]]
        self.assertEqual(expected, [2, 0, 2])
        self.assertEqual(data["totals"]["rival"], 1)
        self.assertEqual(data["totals"]["missing"], 3)
        self.assertEqual(self.replay(intervals, "")["totals"]["missing"], 4)

    def test_invalid_references(self):
        for intervals in (
            "",
            "1,1000,42,36",
            "0,0,42,36",
            "0,1000,42,36\n900,2000,42,36",
            "0,1000,42,36\n1001,2000,42,36",
            "0,1000,42",
            "0,1000,42,",
            "0,1000,0,36",
            "0,1000,42,nan",
            "0,1000,withheld,36",
        ):
            with self.subTest(intervals=intervals), self.assertRaises(ValueError):
                self.replay(intervals, "")

    def test_invalid_observations_and_grid(self):
        interval = "0,2000,42,36"
        for readings in (
            "0,42\n0,36",
            "1000,42\n0,36",
            "2000,42",
            "1,42",
            "-1000,42",
            "0,42,36",
            "0,none",
            "0,inf",
            "0,-42",
            "0,",
        ):
            with self.subTest(readings=readings), self.assertRaises(ValueError):
                self.replay(interval, readings)
        for tick in (0, -1, 0.5, True):
            with self.subTest(tick=tick), self.assertRaises(ValueError):
                self.replay(interval, "", tick)
