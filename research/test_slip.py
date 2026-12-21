"""Paired counterexamples separate angular offsets from persistent changes."""

import math
import unittest

import numpy as np

from campaign.r3.slip import cases, guard


class SlipTest(unittest.TestCase):
    def test_pure_shift_and_true_change(self):
        for fs in (10, 25):
            t = np.arange(12 * fs + 1) / fs
            phase = 2 * np.pi * 0.8 * t + 0.3
            x = 0.3 * np.sin(phase + 0.45 * (t > 11))
            self.assertAlmostEqual(guard(t, x, 48, 56), 48)
            self.assertTrue(math.isnan(guard(t, x, 48, math.nan)))
            changed = 0.3 * np.sin(phase + 2 * np.pi * 8 / 60 * np.maximum(0, t - 11))
            self.assertEqual(guard(t, changed, 48, 56), 56)

    def test_same_history_and_correct_endpoint_labels(self):
        for fs in (10, 25):
            block = list(cases(18100, fs))
            self.assertEqual(len(block), 16)
            base = next(s for s in block if s.scene == "steady")
            step = next(s for s in block if s.scene == "rate")
            self.assertTrue(5 <= abs(base.target - step.target) <= 12)
            for s in block:
                np.testing.assert_array_equal(s.time, base.time)
                np.testing.assert_array_equal(s.x[: 10 * fs], base.x[: 10 * fs])
                if s.scene == "stop":
                    self.assertTrue(math.isnan(s.target))
                elif s.scene in ("rate", "both"):
                    self.assertEqual(s.target, step.target)
                else:
                    self.assertEqual(s.target, base.target)
