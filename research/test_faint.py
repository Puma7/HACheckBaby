"""Controls for the residual veto and falsification criteria."""

import math
import unittest
from unittest.mock import patch

import numpy as np

from campaign.faint.run import SOURCE, WEAK, conclusions, measure, replay, veto


class FaintTest(unittest.TestCase):
    def test_amplitude_change_accepts_only_positive_gain(self):
        for fs in (10, 25):
            t = np.arange(6 * fs + 1) / fs
            wave = np.sin(2 * np.pi * t * 0.8)
            for drift in (-0.035, 0, 0.035):
                baseline = 0.35 + t * drift
                for amplitude in (0.07, 0, -0.07):
                    x = baseline + np.where(t < 5, 0.32, amplitude) * wave
                    result = veto(t, x, 48)
                    if amplitude > 0:
                        self.assertEqual(result, 48)
                    else:
                        self.assertTrue(math.isnan(result))

    def test_reject_impulse_or_invalid_data(self):
        t = np.arange(121) / 10
        x = np.sin(2 * np.pi * t)
        self.assertTrue(math.isnan(veto(t, x, math.nan)))
        self.assertTrue(math.isnan(veto(t[:45], x[:45], 60)))
        self.assertTrue(math.isnan(veto(np.delete(t, 50), np.delete(x, 50), 60)))
        x[-5] += 0.35
        self.assertTrue(math.isnan(veto(t, x, 60)))
        x[-5] = math.nan
        self.assertTrue(math.isnan(veto(t, x, 60)))

    def test_native_gate_and_blinded_suffix(self):
        s = WEAK["trace"](14100, 25, "weak", "none")
        # A change in the labels or outside the selected suffix cannot matter.
        copy = WEAK["trace"](14100, 25, "copy", "none")
        np.testing.assert_array_equal(s.x, copy.x)
        copy.x[:-150] = math.nan
        rows = ["unusable 0 nan nan nan nan nan"] + ["periodic 150 48 48 48 48 48"] * 2
        with patch.dict(SOURCE, {"native": lambda _: rows}):
            matrix, gates = replay([s, s, copy])
        self.assertEqual(gates.tolist(), [False, True, True])
        self.assertTrue(np.isnan(matrix[0]).all())
        np.testing.assert_array_equal(matrix[1], matrix[2])
        self.assertEqual(matrix[1, 0], 48)
        with patch.dict(SOURCE, {"native": lambda _: []}):
            with self.assertRaises(ValueError):
                replay([s])

    def test_veto_cannot_create_output_or_hide_lost_hits(self):
        rates = np.array([[48, 48, 48, math.nan], [52, 52, 52, math.nan]])
        truth = np.array([48, 48])
        accepted = np.array([True, True])
        rows = list(measure("weak", truth, rates, accepted))
        self.assertEqual(rows[-1]["lost"], 1)
        self.assertEqual(rows[-1]["fewer_reports"], 2)
        self.assertEqual(rows[-1]["within2"], 0)
        with self.assertRaises(ValueError):
            list(measure("weak", truth, rates, ~accepted))
        with self.assertRaises(ValueError):
            list(measure("pause", truth, rates, accepted))
        rates[0, -1] = 49
        with self.assertRaises(ValueError):
            list(measure("weak", truth, rates, accepted))

    def test_nonvacuous_retention_and_strict_reduction(self):
        rows = []
        for scene in WEAK["SCENES"]:
            for method in ("adaptive", "veto"):
                hits = 10 if method == "adaptive" else 9
                if scene == "faint":
                    hits = 0
                if scene == "weak" and method == "veto":
                    hits = 8
                rows.append(
                    dict(
                        scene=scene,
                        method=method,
                        within2=hits,
                        reported=0,
                        wrong=int(method == "adaptive"),
                    )
                )
        verdict = dict(conclusions(rows))
        self.assertEqual(verdict["faint"], "inconclusive")
        self.assertEqual(verdict["weak"], "fail")
        self.assertEqual(verdict["drop"], "pass")
        self.assertEqual(verdict["step_drop"], "pass")
        self.assertEqual(verdict["rival"], "fail")
        self.assertEqual(verdict["loud_noise"], "fail")
