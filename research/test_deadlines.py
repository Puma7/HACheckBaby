"""Check deadlines separately from availability and estimator decisions."""

import csv
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).parent / "campaign/deadlines"
STUDY = runpy.run_path(str(HERE / "run.py"))


def table(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        return {
            (int(row["fs"]), row["mode"], int(row["gap_ms"])): row
            for row in csv.DictReader(stream)
        }


class DeadlineTest(unittest.TestCase):
    def test_denominators(self):
        for prefix, total in (("", 384), ("holdout-", 768)):
            old = table(prefix + "alpha3.csv")
            new = table(prefix + "alpha4.csv")
            self.assertEqual(len(old), 12)
            self.assertEqual(old.keys(), new.keys())
            for key, row in new.items():
                self.assertEqual(row["waiting"], old[key]["waiting"])
                self.assertEqual(int(row["ticks"]), total)
                self.assertEqual(
                    sum(
                        int(row[k])
                        for k in ("waiting", "completed", "cancelled", "missed")
                    ),
                    total,
                )
                self.assertLessEqual(int(row["reports"]), int(row["completed"]))
                self.assertLessEqual(int(row["by_500ms"]), int(row["completed"]))
                if key[1] == "R2":
                    self.assertEqual(row, old[key])
                elif key[2] == 5:
                    self.assertEqual(int(row["missed"]), 0)
        self.assertEqual(int(old[25, "R4", 10]["missed"]), 521)
        self.assertEqual(int(new[25, "R4", 10]["missed"]), 3)

    def test_lost_record_and_changed_rate_are_errors(self):
        old = ["1", "25", "steady", "R4", "5", "8", "complete", "110", "42"]
        for result in (["missed", "", ""], ["complete", 100, "43"]):
            with self.assertRaises(ValueError):
                STUDY["compare"]([old], [old[:6] + result])

    def test_reject_skipped_heartbeat(self):
        with self.assertRaisesRegex(ValueError, "Missing or reordered"):
            STUDY["validate"]([(1, 25, "steady", None)], ["R2 1 8 waiting"])
