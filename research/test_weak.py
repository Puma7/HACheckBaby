"""A matched phase can come from the wrong source or precede a stop."""

import math
import unittest

import numpy as np

from campaign.adaptive.weak import continuity, trace


class WeakTest(unittest.TestCase):
    def test_matched_and_stopped(self):
        for fs in (10, 25):
            t = np.arange(12 * fs + 1) / fs
            tone = np.sin(2 * np.pi * t)
            baseline = 0.35 - 0.035 * t
            original = 0.32 * tone + baseline
            low = t > 10.8
            x = np.where(low, baseline + 0.07 * tone, original)
            self.assertEqual(continuity(t, x, 60, 53), 60)
            self.assertEqual(continuity(t, x, math.nan, 53), 53)
            self.assertEqual(continuity(t, original, 60, 53), 53)
            x[low] = baseline[low] + 0.12
            x[-3] += 0.35
            self.assertTrue(math.isnan(continuity(t, x, 60, math.nan)))

    def test_waveform_pair_and_step(self):
        for fs in (10, 25):
            s = trace(11100, fs, "weak", "none")
            copy = trace(11100, fs, "copy", "none")
            step = trace(11100, fs, "step_drop", "none")
            self.assertTrue(math.isnan(copy.target))
            np.testing.assert_array_equal(s.x, copy.x)
            self.assertAlmostEqual(step.target, s.target + 8)
            before = np.rint(s.time * fs) / fs <= 10.8
            np.testing.assert_array_equal(step.x[before], s.x[before])
            self.assertFalse(np.array_equal(step.x[~before], s.x[~before]))
