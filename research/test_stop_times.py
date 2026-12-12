"""Paired stop and frequency controls use separate smoke seeds."""

import math
import unittest

import numpy as np

from campaign.r3.stops import AGES, cases, floor


class StopTimesTest(unittest.TestCase):
    def test_intervention_does_not_change_background(self):
        for fs in (10, 25):
            pairs = {(a, s.scene): s for a, s in cases(19100, fs)}
            ref = pairs[0.4, "steady"]
            t = np.arange(len(ref.x)) / fs
            for (age, scene), s in pairs.items():
                np.testing.assert_array_equal(s.time, ref.time)
                before = t <= 12 - age
                np.testing.assert_array_equal(s.x[before], ref.x[before])
                if scene == "steady":
                    np.testing.assert_array_equal(s.x, ref.x)
                if scene in ("stop", "impulse", "loud"):
                    self.assertTrue(math.isnan(s.target))
                else:
                    self.assertTrue(math.isfinite(s.target))
            for age in AGES:
                stop = pairs[age, "stop"]
                after = t > 12 - age
                np.testing.assert_array_equal(
                    stop.x[after], pairs[1.2, "stop"].x[after]
                )
                delta = pairs[age, "impulse"].x - stop.x
                self.assertEqual(np.count_nonzero(delta), 1)
                self.assertAlmostEqual(float(delta.max()), 0.35, places=6)

    def test_floor_can_only_remove_a_value(self):
        for fs in (10, 25):
            t = np.arange(12 * fs + 1) / fs
            wave = 0.3 * np.sin(2 * np.pi * 0.8 * t)
            base = 0.2 - 0.03 * t
            x = base + wave
            self.assertEqual(floor(t, x, 48, 47), 47)
            self.assertTrue(math.isnan(floor(t, x, 48, math.nan)))
            x[t > 11] = base[t > 11]
            x[-2] += 0.35
            self.assertTrue(math.isnan(floor(t, x, 48, 47)))
