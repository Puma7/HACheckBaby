"""Fault injection for independent clock, heartbeat and arrival pairing."""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from lab_capture import analyze

FIXTURE = Path(__file__).parent / "fixtures/r5-synthetic"
LIMITS = dict(
    first_ms=2000, tick_ms=2000, uncertainty_ms=2, max_drift_ppm=100, deadline_ms=500
)


def record(ident, end, rate=42):
    return f"v1,{ident},{end},I,1,12.00,0.0200,0.500,51,5.000,{rate},nan,nan,nan,nan,nan,nan,nan,0"


class LabCaptureTest(unittest.TestCase):
    def score(
        self,
        ticks,
        arrivals=(),
        sync=((0, 0), (10000, 10000), (20000, 20000)),
        reference=((0, 12001, 42, "none"),),
        **options,
    ):
        with TemporaryDirectory() as work:
            folder = Path(work)
            for name, header, data in (
                ("reference", "start_ms,end_ms,target_cpm,rival_cpm", reference),
                ("ticks", "at_ms,id,controller_ms,published_ms,state", ticks),
                ("arrivals", "received_ms,state", arrivals),
                ("sync", "controller_ms,bench_ms", sync),
            ):
                with (folder / f"{name}.csv").open(
                    "w", encoding="utf-8", newline=""
                ) as stream:
                    writer = csv.writer(stream)
                    writer.writerow(header.split(","))
                    writer.writerows(data)
            return analyze(folder, **(LIMITS | options))

    def test_adaptive_delivery(self):
        state = (
            record(4, 8).replace("v1", "v2").replace(",I,1,", ",I,113,")
            + ",42,42,8000,8100"
        )
        result = self.score([(8000, 4, 8000, 8100, state)], [(8200, state)])
        with self.assertRaisesRegex(ValueError, "timestamps disagree"):
            self.score([(8000, 4, 8000, 8101, state)])
        self.assertEqual(result["totals"]["R2"]["matched"], 1)
        self.assertEqual(result["totals"]["R4"]["matched"], 1)
        self.assertEqual(result["totals"]["E"]["withheld"], 1)

    def test_adapter_fixture(self):
        result = analyze(FIXTURE, **LIMITS)
        self.assertEqual((result["expected"], result["completed"]), (13, 8))
        for counts in result["totals"].values():
            self.assertEqual(sum(counts.values()), 13)
        self.assertEqual(
            result["totals"]["E"],
            dict(
                waiting=3,
                ambiguous=3,
                missing_heartbeat=1,
                stale=1,
                rival=2,
                withheld=2,
                neither=1,
            ),
        )
        self.assertEqual(
            result["delivery"],
            dict(
                status_events=3,
                on_time=6,
                out_of_order=1,
                duplicates=1,
                late=1,
                missing=1,
            ),
        )
        self.assertEqual(result["decisions"][5]["original_at_ms"], 8000)
        self.assertEqual(result["decisions"][7]["age_ms"], 2455)
        stop = result["segments"][1]["methods"]["E"]
        self.assertEqual(
            (
                stop["reports"],
                stop["reports_after_withholding"],
                stop["last_report_offset_ms"],
            ),
            (3, 1, 6717),
        )

    def test_identical_rates_distinct_ids_wrap_and_delivery_after_stop(self):
        first = record(999999, 8)
        second = record(0, 10)
        result = self.score(
            [(8000, 999999, 8000, 8020, first), (10000, 0, 10000, 10050, second)],
            [(10100, second), (10200, first), (10300, first)],
            reference=((0, 9000, 42, "none"), (9000, 12001, "none", 42)),
        )
        self.assertEqual(
            result["totals"]["A"], dict(missing_heartbeat=4, matched=1, rival=1)
        )
        self.assertEqual(result["totals"]["E"]["disabled"], 2)
        self.assertTrue(result["decisions"][3]["arrived_after_segment"])
        self.assertEqual(result["decisions"][3]["outcomes"]["A"], "matched")
        self.assertEqual(result["delivery"]["duplicates"], 1)
        self.assertEqual(result["delivery"]["out_of_order"], 1)

    def test_deadline_clock_drift_and_missing_data(self):
        state = record(5, "9.900")
        result = self.score(
            [
                (6000, 3, 6000, "", "off"),
                (8000, 4, 8000, "", ""),
                (10000, 5, 10000, 10040, state),
            ],
            [(10400, state)],
            sync=((0, 0), (10000, 10002), (20000, 20002)),
        )
        self.assertAlmostEqual(result["clock"]["drift_ppm"], 100)
        self.assertEqual(result["delivery"]["uncertain"], 1)
        self.assertAlmostEqual(result["decisions"][4]["age_ms"], 499.01)
        self.assertEqual(
            result["totals"]["A"],
            dict(missing_heartbeat=3, off=1, missing_record=1, matched=1),
        )

    def test_reject_bad_sync_and_edges(self):
        tick = (8000, 4, 8000, 8020, record(4, 8))
        for sync in (
            [(0, 0), (9000, 9000)],
            [(0, 0), (10000, 10010), (20000, 20000)],
            [(0, 0), (5000, 5000), (10000, 10002)],
            [(0, 0), (9000, 9000), (8000, 8000)],
            [(0, 0), (4000, 4000), (8000, 8000)],
        ):
            with self.subTest(sync=sync), self.assertRaises(ValueError):
                self.score([tick], sync=sync)
        for edge in (7999, 8000, 8002):
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                self.score(
                    [tick],
                    reference=((0, edge, 42, "none"), (edge, 12001, "none", "none")),
                )
        ref = ((0, 8000, 42, "none"), (8000, 12001, "none", "none"))
        self.assertEqual(
            self.score([tick], reference=ref, uncertainty_ms=0)["totals"]["A"][
                "neither"
            ],
            1,
        )

    def test_conflicts_cannot_score(self):
        tick = (8000, 4, 8000, 8020, record(4, 8))
        for ticks in (
            [tick, tick],
            [tick, (10000, 6, 10000, "", "waiting")],
            [(8000, 4, 8000, 8020, record(3, 8))],
            [(8000, 4, 8000, 8020, record(4, 6))],
            [(8000, 4, 8000, 8020, record(4, 8.1))],
            [(8000, 4, 8000, 7900, record(4, 8))],
            [(8000, 4, 8000, 8020, "invalid")],
            [(8000, 4, 8000, 8020, record(4, 8, 0))],
            [tick, (10000, 5, 10000, 10040, record(5, 10).replace("12.00", "11.00"))],
            [tick, (10000, 5, 10000, 8020, record(4, 8, 41))],
        ):
            with self.subTest(ticks=ticks), self.assertRaises(ValueError):
                self.score(ticks)
        for arrivals in (
            [(8100, record(4, 8, 43))],
            [(8000, record(4, 8))],
            [(8200, record(4, 8)), (8100, record(4, 8))],
        ):
            with self.subTest(arrivals=arrivals), self.assertRaises(ValueError):
                self.score([tick], arrivals)
