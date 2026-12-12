"""Cross-platform replay must preserve the decisions behind the summaries."""

import tempfile
import unittest
from pathlib import Path

from campaign.reproduce import compare_values, digest, read


class CampaignTest(unittest.TestCase):
    def compare(self, windows="640", hits="298", mae="2.1312"):
        return compare_values(
            ["windows", "within2", "mae"],
            {("E",): ["640", "298", "2.1312"]},
            {("E",): [windows, hits, mae]},
        )

    def test_rounding_only(self):
        self.assertEqual(self.compare(mae="2.1313"), ({"mae": 0.0001}, []))
        for bad in ("2.133", "nan", "inf", ""):
            with self.subTest(mae=bad):
                self.assertEqual(len(self.compare(mae=bad)[1]), 1)

    def test_counts_are_exact(self):
        _, wrong = self.compare(windows="40", hits="29", mae="2.1311")
        self.assertEqual([x[1] for x in wrong], ["windows", "within2"])

    def test_tables(self):
        with tempfile.TemporaryDirectory() as work:
            table = Path(work) / "summary.csv"
            table.write_bytes(b"method,hits\r\nE,298\r\n")
            old = digest(table)
            table.write_bytes(b"method,hits\nE,298\n")
            self.assertEqual(old, digest(table))
            self.assertEqual(read(table, 1)[1], {("E",): ["298"]})
            for extra in (b"E,299\n", b"A\n", b"A,8,7\n"):
                table.write_bytes(b"method,hits\nE,298\n" + extra)
                with self.assertRaises(ValueError):
                    read(table, 1)

