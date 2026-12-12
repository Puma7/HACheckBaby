"""Protocol controls for the offline adaptive replay."""

import math
import unittest
from unittest.mock import patch

import numpy as np

from campaign.adaptive.run import (
    BIASES,
    METHODS,
    R1,
    SOURCE,
    estimate,
    measure,
    replay,
    trace,
)


class AdaptiveTest(unittest.TestCase):
    def test_linear_baselines_and_no_native_e(self):
        for fs in (10, 25):
            t = np.arange(12 * fs + 1) / fs
            for dc, drift in BIASES.values():
                x = 0.32 * np.sin(2 * np.pi * 0.8 * t + 0.5) + dc + drift * t
                e, recent, _, joint, agree, result = estimate(t, x, 48, math.nan)
                self.assertTrue(math.isnan(e) and math.isnan(recent))
                self.assertAlmostEqual(joint, 48, delta=0.1)
                self.assertAlmostEqual(agree, 48, delta=0.1)
                self.assertEqual(result, agree)

    def test_recent_motion_veto_and_fallback(self):
        t = np.arange(301) / 25
        x = 0.32 * np.sin(2 * np.pi * 0.8 * t)
        with patch.dict(R1, {"local": lambda *_: (40, 48, 48)}):
            e, recent, _, _, agree, result = estimate(t, x, 48, 47)
            self.assertTrue(math.isnan(agree))
            self.assertEqual((e, recent, result), (47, 47, 47))
        x[t > 10.8] = 0
        x[-12] = 0.35
        e, recent, _, _, agree, result = estimate(t, x, 48, 47)
        self.assertEqual(e, 47)
        self.assertTrue(np.isnan([recent, agree, result]).all())

    def test_missing_and_invalid_observations(self):
        t = np.arange(121) / 10
        x = np.sin(2 * np.pi * t)
        for stamp in (t[:40], t[::-1], np.delete(t, 90), t * math.nan):
            self.assertTrue(
                np.isnan(estimate(stamp, x[: len(stamp)], 60, 59)[1:]).all()
            )
        x[95] = math.nan
        self.assertTrue(np.isnan(estimate(t, x, 60, 59)[1:]).all())

    def test_native_gate_and_shortened_suffix(self):
        s = trace(9200, 25, "steady", "pos_down")
        useful = s.x[-150:].copy()
        s.x[:-150] = math.nan
        rows = ["unusable 0 nan nan nan nan nan", "periodic 150 48 48 48 48 48"]
        with patch.dict(SOURCE, {"native": lambda _: rows}):
            values, accepted = replay([s, s])
        self.assertEqual(accepted.tolist(), [False, True])
        self.assertTrue(np.isnan(values[0]).all())
        self.assertEqual(values[1, 1], 48)
        np.testing.assert_allclose(
            values[1], estimate(s.time[-150:], useful.astype(float), 48, 48)
        )

    def test_scoring_withheld_and_wrong(self):
        values = np.full((3, len(METHODS)), math.nan)
        values[:, 0] = [40, 41, math.nan]
        values[:, -1] = [42, 43, 40]
        ids = np.array([3, 3, 4])
        truth = np.full(3, 40.0)
        passed = np.ones(3, bool)
        rows = list(measure("test", "example", ids, truth, values, passed))
        self.assertEqual(rows[0]["withheld"], 1)
        self.assertEqual(rows[-1]["within2"], 2)
        self.assertEqual(rows[-1]["wrong"], 1)
        self.assertEqual(rows[-1]["gained_E"], 1)
        self.assertEqual(rows[-1]["lost_E"], 1)
        truth[:] = math.nan
        controls = list(measure("test", "stop", ids, truth, values, passed))
        self.assertEqual(controls[0]["reported"], 2)
        self.assertEqual(controls[0]["within2"], "")
        truth[1] = 40
        with self.assertRaises(ValueError):
            list(measure("test", "mixed", ids, truth, values, passed))
