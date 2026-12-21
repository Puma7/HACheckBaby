"""Adversarial controls for the single-cell interference replay."""

import math
import unittest

import numpy as np

from campaign.interference.run import ALIASES, R2, Case, cases, decisions, measure


class InterferenceTest(unittest.TestCase):
    def test_paired_grid_and_indistinguishable_sources(self):
        for fs in (10, 25):
            stamp, scenes = cases(15100, fs)
            self.assertTrue(np.all(np.diff(stamp) > 0))
            self.assertEqual((stamp[0], stamp[-1]), (0, 12))
            by_name = {s.name: s for s in scenes}
            self.assertEqual(len(by_name), 26)
            for original, alias in ALIASES:
                a, b = by_name[original], by_name[alias]
                np.testing.assert_array_equal(a.x, b.x)
                self.assertNotEqual(np.isfinite(a.rival), np.isfinite(b.rival))
            before = np.rint(stamp * fs) / fs <= 10.8
            np.testing.assert_array_equal(
                by_name["on_alone"].x[before], by_name["stop_alone"].x[before]
            )
            # The competing tone continues with exactly the same samples.
            np.testing.assert_allclose(
                by_name["on_near"].x - by_name["on_alone"].x,
                by_name["stop_near"].x - by_name["stop_alone"].x,
                atol=1e-12,
            )
            for swing in (0.8, 1.4):
                clean = by_name[f"direct_{swing}"].x
                fixed = by_name[f"static_120_{swing}"].x
                corrected = by_name[f"centered_120_{swing}"].x
                self.assertGreater(np.std(clean - fixed), 0.3)
                self.assertLess(np.std(clean - corrected), 0.03)

    def test_agreement_must_expose_reuse_and_reject_missing_inputs(self):
        raw = np.full((5, len(R2["METHODS"])), math.nan)
        for name, rates in (
            ("E", [36, 36, 36, math.nan, math.nan]),
            ("agree", [math.nan, 38, 38.01, 42, math.nan]),
            ("adaptive", [36, 38, 38.01, 42, math.nan]),
        ):
            raw[:, R2["METHODS"].index(name)] = rates
        values, fallback = decisions(raw)
        np.testing.assert_equal(values[:, 2], [36, 38, math.nan, math.nan, math.nan])
        self.assertEqual(fallback.tolist(), [True, False, False, False, False])
        accepted = np.array([True, True, True, True, False])
        scene = Case("test", np.array([]), 36, 39)
        row = list(measure(scene, values, accepted, fallback))[2]
        self.assertEqual(row["native_rejected"], 1)
        self.assertEqual(row["method_withheld"], 2)
        self.assertEqual(row["target_only"], 1)
        self.assertEqual(row["ambiguous"], 1)
        self.assertEqual(row["reused_E"], 1)
        with self.assertRaises(ValueError):
            list(measure(scene, values, ~accepted, fallback))

    def test_doubling_and_false_reports_are_overlays(self):
        rates = np.array([34, 72, 50, math.nan])
        values = np.column_stack((rates, rates, rates))
        accepted = np.ones(4, bool)
        fallback = np.zeros(4, bool)
        for target in (36, math.nan):
            scene = Case("test", np.array([]), target, 72)
            row = list(measure(scene, values, accepted, fallback))[1]
            self.assertEqual(row["rival_only"], 1)
            self.assertEqual(row["double_target"], int(target == 36))
            self.assertEqual(row["absent_reports"], 0 if target == 36 else 3)
            keys = ("target_only", "rival_only", "ambiguous", "neither")
            self.assertEqual(sum(row[k] for k in keys), row["reported"])
