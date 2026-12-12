"""Run with python -m unittest discover -s hardware."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bench_metrics import compare


FIXTURES = Path(__file__).parent / "fixtures"


class BenchTest(unittest.TestCase):
    def test_synthetic_trace(self):
        actual = compare(FIXTURES / "reference.csv", FIXTURES / "observed.csv")
        self.assertEqual(actual["hint"], dict(expected=2, missed=1, unexpected=1, duplicates=1,
                                               latency_ms=[34000], p95_ms=34000))
        self.assertEqual(actual["fault"], dict(expected=2, missed=1, unexpected=0, duplicates=0,
                                                latency_ms=[5000], p95_ms=5000))

    def test_missing_and_late(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.csv"
            path.write_text("at_ms,event\n150000,hint\n", encoding="utf-8")
            actual = compare(FIXTURES / "reference.csv", path)
            self.assertEqual(actual["hint"]["missed"], 2)
            self.assertEqual(actual["hint"]["unexpected"], 1)
            self.assertIsNone(actual["fault"]["p95_ms"])

    def test_invalid_times(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.csv"
            for events in ("200,hint\n100,hint", "-1,hint", "780000,hint"):
                path.write_text(f"at_ms,event\n{events}\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    compare(FIXTURES / "reference.csv", path)

