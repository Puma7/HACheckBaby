"""Synthetic fixtures only. No HA connection or recordings."""

import csv
import io
import unittest

from records import decode, summarize

SAMPLE = (
    "v1,123,12.000,I,7,12.00,0.0200,0.500,121,12.000,"
    "30.000,29.900,30.250,nan,nan,0.9000,nan,nan,195"
)


def changed(*pairs):
    values = SAMPLE.split(",")
    for i, v in pairs:
        values[i] = v
    return ",".join(values)


class RecordsTests(unittest.TestCase):
    def test_adaptive_presets(self):
        row = changed((0, "v2"), (4, "113"), (11, "nan"), (12, "nan"), (15, "nan"))
        counts, groups = summarize(
            io.StringIO(row + ",31,32,12000,12001\n" + row + ",31,nan,12000,12002")
        )
        self.assertEqual(counts["valid"], 2)
        group = next(iter(groups.values()))
        self.assertEqual(set(group), {"A", "E", "R2", "R4"})
        self.assertEqual(group["R4"].abstained, 1)
        self.assertEqual(group["R2"].paired, 2)
        self.assertEqual(group["R4"].total, 2)
        for bad in (
            row,
            row + ",nan,33",
            row + ",31,99",
            row.replace(",I,", ",A,") + ",31,32",
            row.replace(",113,", ",49,") + ",31,32",
            row.replace("v2", "v1") + ",31,32",
        ):
            with self.assertRaises(ValueError):
                decode((bad + ",12000,12001").split(","))

    def test_same_row_and_abstention(self):
        missing = changed((1, "124"), (12, "nan"), (15, "nan"), (11, "30.100"))
        counts, groups = summarize(io.StringIO(SAMPLE + "\n" + missing))
        self.assertEqual(counts["valid"], 2)
        group = next(iter(groups.values()))
        self.assertEqual(set(group), set("ABC"))
        self.assertEqual(group["A"].paired, 0)
        self.assertEqual(group["B"].paired, 2)
        self.assertAlmostEqual(group["B"].total, 0)
        self.assertAlmostEqual(group["B"].absolute, 0.2)
        self.assertEqual(group["C"].abstained, 1)
        self.assertEqual(group["C"].paired, 1)
        self.assertAlmostEqual(group["C"].total, 0.25)

    def test_quoted_history_and_states(self):
        stream = io.StringIO()
        out = csv.writer(stream)
        out.writerow(["entity_id", "state", "last_changed"])
        for state in [SAMPLE, "off", "waiting", "unknown", "unavailable", "invalid"]:
            out.writerow(["sensor.lab", state, "time"])
        stream.seek(0)
        counts, groups = summarize(stream)
        self.assertEqual(len(groups), 1)
        self.assertEqual(
            dict(counts),
            dict(valid=1, invalid=1, off=1, waiting=1, unknown=1, unavailable=1),
        )

    def test_group_settings_and_missing_baseline(self):
        no_a = changed((4, "6"), (10, "nan"))
        data = "\n".join([no_a, SAMPLE, changed((6, "0.0150"))])
        counts, groups = summarize(io.StringIO(data))
        self.assertEqual(counts["valid"], 3)
        self.assertEqual(len(groups), 3)
        group = groups["I", 6, 12, 0.02, 0.5]
        self.assertNotIn("A", group)
        self.assertEqual(group["C"].paired, 0)
        self.assertEqual(group["C"].enabled, 1)

    def test_sparse_suffix_retains_only_full_window_estimates(self):
        slow = [(4, "31"), (5, "6.00"), (8, "46"), (9, "6.000")]
        data = changed(*slow, (12, "nan"), (15, "nan"))
        counts, groups = summarize(io.StringIO(data))
        self.assertEqual(counts["valid"], 1)
        group = next(iter(groups.values()))
        self.assertEqual(group["B"].paired, 1)
        self.assertEqual(group["C"].abstained, 1)
        with self.assertRaises(ValueError):
            decode(changed(*slow).split(","))

    def test_reject_bad_record(self):
        for pair in [
            (0, "v2"),
            (1, "1000000"),
            (2, "inf"),
            (3, "unknown"),
            (4, "0"),
            (4, "32"),
            (4, "3"),
            (5, "11.90"),
            (6, "0.0500"),
            (7, "0.100"),
            (8, "50"),
            (9, "nan"),
            (10, "nan"),
            (11, "inf"),
            (11, "-1"),
            (12, "nan"),
            (13, "33"),
            (15, "0.4900"),
            (15, "1.1000"),
            (16, "0.7000"),
            (18, "-1"),
        ]:
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                decode(changed(pair).split(","))
        counts, groups = summarize(io.StringIO(SAMPLE + ",extra\nv2\n"))
        self.assertEqual(counts["invalid"], 2)
        self.assertFalse(groups)

    def test_mixed_entity_or_malformed_csv_fails(self):
        for text in [
            "entity_id,state\nx,off\ny,waiting",
            "state,state\noff,waiting",
            "state\n" + SAMPLE,
        ]:
            with self.assertRaises(ValueError):
                summarize(io.StringIO(text))


if __name__ == "__main__":
    unittest.main()
