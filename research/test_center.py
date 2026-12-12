"""Check I/Q translation controls, unwrap behavior and paired denominators."""

import math
import unittest

import numpy as np

from campaign.interference.center import FIXED, pairs, phase, score


class CenterTest(unittest.TestCase):
    def test_matched_static_offset_and_circle_fit(self):
        for fs in (10, 25):
            data = list(pairs(16100, fs))
            self.assertEqual(len(data), 12)
            for direct, static in zip(data[::2], data[1::2], strict=True):
                np.testing.assert_array_equal(direct[1], static[1])
                np.testing.assert_allclose(static[2] - direct[2], FIXED, atol=1e-12)
                np.testing.assert_allclose(direct[3], static[3], atol=1e-9, rtol=0)
                self.assertAlmostEqual(direct[4], static[4], places=9)
                self.assertEqual(math.isnan(static[5]), static[0].startswith("still_"))

    def test_branch_cut_and_invalid_phase(self):
        x, wrapped = phase(np.exp(1j * np.arange(2.5, 5, 0.1)))
        self.assertTrue(wrapped)
        np.testing.assert_allclose(np.diff(x), 0.1, atol=1e-6)
        for value in (0, math.nan, math.inf):
            with self.assertRaises(ValueError):
                phase(np.array([1, value]))

    def test_direct_correction_vs_withholding(self):
        # The first doubled estimate becomes a hit and the second simply disappears.
        rates = np.array([[72, 36], [72, np.nan], [36, 44], [np.nan, 36]])
        rates = np.repeat(rates[:, :, None], 2, axis=2)
        accepted = np.array([[1, 1], [1, 0], [1, 1], [1, 1]], dtype=bool)
        args = rates, accepted, np.zeros_like(accepted), np.array([0, 0.1, 0.2, 0.3])
        rows = list(score("case", 36, *args))
        base, corrected = rows[0], rows[2]
        self.assertEqual(base["method_withheld"], 1)
        self.assertEqual(corrected["native_rejected"], 1)
        self.assertEqual(corrected["double_to_hit"], 1)
        self.assertEqual(corrected["double_to_withheld"], 1)
        self.assertEqual(corrected["gained_hits"], 2)
        self.assertEqual(corrected["lost_hits"], 1)
        self.assertEqual(corrected["center_error_gt_0_1"], 2)
        control = list(score("case", math.nan, *args))[2]
        self.assertEqual(control["control_reports"], 3)
        self.assertEqual(control["hits"] + control["doubled"], 0)
