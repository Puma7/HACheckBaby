"""Falsification controls for the step experiment, independent of stored CSVs."""

import math
import unittest
from unittest.mock import patch

import numpy as np

from campaign.r3.model import piecewise
from campaign.r3.run import AGES, SOURCE, changes, interval, measure, replay


class StepTest(unittest.TestCase):
    def test_blind_clean_step_and_negative_controls(self):
        for fs in (10, 25):
            t = np.arange(12 * fs + 1) / fs
            baseline = -0.3 + 0.035 * t
            angle = 2 * np.pi * 0.8 * t + 0.7
            for change in (-9, 9):
                delta = 2 * np.pi * change / 60 * np.maximum(0, t - 10.85)
                x = baseline + 0.3 * np.sin(angle + delta)
                self.assertAlmostEqual(piecewise(t, x, 48, 48), 48 + change)
                self.assertTrue(math.isnan(piecewise(t, x, 48, math.nan)))
            for x in (baseline, baseline + 0.3 * np.sin(angle)):
                self.assertEqual(piecewise(t, x, 48, 47), 47)
            self.assertEqual(piecewise(t, x, math.nan, 47), 47)
            self.assertEqual(piecewise(t[::-1], x, 48, 47), 47)

    def test_paired_grid_and_displaced_truth(self):
        for fs in (10, 25):
            samples = list(changes(13100, fs))
            self.assertEqual(len(samples), 2 * len(AGES) + 4)
            base = samples[-4].target
            for age, up, down in zip(
                AGES, samples[:-4:2], samples[1:-4:2], strict=True
            ):
                before = np.arange(len(up.x)) / fs <= 12 - age
                np.testing.assert_array_equal(up.x[before], down.x[before])
                self.assertFalse(np.array_equal(up.x[~before], down.x[~before]))
                self.assertAlmostEqual((up.target + down.target) / 2, base)
                self.assertTrue(5 <= up.target - base <= 12)
            self.assertAlmostEqual(samples[-2].target, samples[0].target)
            self.assertTrue(math.isnan(samples[-1].target))
            # The replay must not consult scene or truth when choosing a rate.
            a = samples[0]
            b = SOURCE["Input"](999, fs, "unknown", a.time, a.x, math.nan)
            row = f"periodic {min(250, len(a.x))} 46 46 46 46 46"
            with patch.dict(
                SOURCE,
                {"native": lambda _: [row, row, "unusable 0 nan nan nan nan nan"]},
            ):
                rates, accepted = replay([a, b, b])
            self.assertTrue(np.isfinite(rates[0, 2]))
            np.testing.assert_array_equal(rates[0], rates[1])
            self.assertEqual(accepted.tolist(), [True, True, False])
            self.assertTrue(np.isnan(rates[-1]).all())

    def test_paired_interval_and_miss_accounting(self):
        ids = np.array([3, 3, 7, 7])
        self.assertEqual(interval(ids, np.array([1, 0, 0, 1])), [50, 50])
        self.assertEqual(interval(ids, np.array([1, 1, -1, -1])), [-100, 100])
        with self.assertRaises(ValueError):
            interval(ids[:3], np.ones(3))
        rates = np.array([[42, 42, 45], [38, 48, 40], [40, 40, 40], [math.nan] * 3])
        gate = np.array([True, True, True, False])
        rows = list(measure("test", "example", ids, np.full(4, 40), rates, gate))
        self.assertEqual(rows[-1]["within2"], 2)
        self.assertEqual(rows[-1]["wrong"], 1)
        self.assertEqual(rows[-1]["native_rejected"], 1)
        self.assertEqual(rows[-1]["gained_adaptive"], 1)
        self.assertEqual(rows[-1]["lost_adaptive"], 1)
        rows = list(measure("test", "negative", ids, np.full(4, math.nan), rates, gate))
        self.assertEqual(rows[-1]["reported"], 3)
        self.assertEqual(rows[-1]["within2"], "")
