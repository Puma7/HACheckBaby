"""Check deadlines separately from availability and estimator decisions."""

import csv
from collections import Counter
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).parent / "campaign/deadlines"
AUDIT = runpy.run_path(str(HERE / "audit.py"))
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


def read_rows(name):
    with (HERE / name).open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


class ReplicationTest(unittest.TestCase):
    def test_denominators(self):
        for file, starts, missed in (
            ("alpha5", 275, 0),
            ("holdout-alpha5", 546, 0),
            ("replication-alpha4", 2469, 20),
            ("replication-alpha5", 2469, 0),
            ("replication-steps7", 2469, 1),
            ("replication-steps6", 2469, 5),
        ):
            rows = read_rows(file + ".csv")
            self.assertEqual(len(rows), 12)
            for r in rows:
                self.assertEqual(
                    int(r["ticks"]),
                    sum(
                        int(r[k])
                        for k in ("waiting", "completed", "cancelled", "missed")
                    ),
                )
                self.assertLessEqual(int(r["reports"]), int(r["completed"]))
                self.assertEqual(int(r["cancelled"]), 0)
                self.assertLess(int(r["max_ms"]), 2000)
                slow = (r["fs"], r["mode"], r["gap_ms"]) == ("25", "R4", "10")
                self.assertEqual(int(r["missed"]), missed if slow else 0)
                if slow:
                    self.assertEqual(int(r["ticks"]) - int(r["waiting"]), starts)

    def test_recovered_scores(self):
        for file, counts in (
            ("recoveries.csv", dict(H=5, A=3, W=3, C=7, R=2)),
            ("holdout-recoveries.csv", dict(W=2, C=1)),
        ):
            rows = read_rows(file)
            self.assertEqual(Counter(r["publication"] for r in rows), counts)
            for r in rows:
                ref = AUDIT["references"](int(r["seed"]))[r["scene"]]
                for key, ms in (
                    ("capture", "snapshot_ms"),
                    ("publication", "published_ms"),
                ):
                    truth = AUDIT["truth"](ref, int(r[ms]))
                    self.assertEqual(AUDIT["score"](float(r["rate"]), *truth), r[key])

    def test_recovery_is_not_a_hit(self):
        core = ["44028", "25", "off_equal", "R2", "10", "7"]
        base = core + ["complete", "100", "0,0,0,0,0,53.152,nan"]
        core[3] = "R4"
        prior = core + ["missed", "", ""]
        now = core + ["complete", "1270", "0,0,0,0,0,53.152,53.152"]
        (result,) = AUDIT["audit"]([base, prior], [base, now])
        self.assertEqual((result["capture"], result["publication"]), ("A", "R"))
        for bad in (core + ["waiting", "", ""], now[:-1] + ["0,0,0,0,0,53.152,nan"]):
            with self.assertRaises(ValueError):
                list(AUDIT["audit"]([base, now], [base, bad]))

    def test_withheld_not_missed(self):
        rows = [
            (1, 25, "hold", "R4", 10, 8, "complete", 900, "1,nan"),
            (1, 25, "hold", "R4", 10, 9, "missed", None, ""),
        ]
        (group,) = STUDY["summary"](rows)
        self.assertEqual(
            (group["reports"], group["completed"], group["missed"]), (0, 1, 1)
        )
