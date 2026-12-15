"""Check the stimuli, label separation, timing and negative controls."""

import math
import unittest

import numpy as np

from campaign.r4.iq import stable
from campaign.r4.local import local
from campaign.r4.model import compete
from campaign.r4.run import score
from campaign.r4.streams import AGES, SCENES, streams
from campaign.r4.transfer import cases


class R4Test(unittest.TestCase):
    def test_interventions_and_control_identity(self):
        for fs in (10, 25):
            data = {name: (t, x, truth) for name, t, x, truth, _ in streams(21100, fs)}
            self.assertEqual(list(data), list(SCENES))
            stamp, signal, base = data["steady"]
            np.testing.assert_array_equal(
                stamp[12 * fs + round(0.4 * fs) :: round(0.4 * fs)], 12 + np.array(AGES)
            )
            self.assertTrue(np.all(np.diff(stamp) > 0))
            np.testing.assert_array_equal(data["replacement"][1], signal)
            self.assertTrue(np.isnan(data["replacement"][2][12 * fs + 1 :]).all())
            self.assertTrue(
                np.isnan(data["restart"][2][12 * fs + 1 : 14 * fs + 1]).all()
            )
            np.testing.assert_array_equal(
                data["restart"][1][14 * fs + 1 :], signal[14 * fs + 1 :]
            )
            for k in ("equal", "near", "apart"):
                np.testing.assert_array_equal(
                    data["on_" + k][1][: 12 * fs + 1],
                    data["off_" + k][1][: 12 * fs + 1],
                )
                self.assertTrue(np.isnan(data["off_" + k][2][-1]))
            end = round(13.2 * fs)
            for name in ("slip", "smooth"):
                self.assertEqual(data[name][1][end], data["step"][1][end])
                self.assertEqual(data[name][2][end], base[end])
                self.assertGreater(abs(data["step"][2][end] - base[end]), 5)
                self.assertFalse(
                    np.array_equal(data[name][1][:end], data["step"][1][:end])
                )
            for name in SCENES:
                if not name.startswith(("on_", "off_")):
                    np.testing.assert_array_equal(
                        data[name][1][: 12 * fs + 1], signal[: 12 * fs + 1]
                    )

    def test_transfer_matches_different_endpoints(self):
        for fs in (10, 25):
            trials = {s.scene: s for s in cases(23100, fs)}
            for background in ("linear_", "curved_"):
                step = trials[background + "step"]
                slip = trials[background + "same_phase"]
                matched = trials[background + "same_rate"]
                self.assertEqual(step.target, matched.target)
                self.assertNotEqual(step.target, slip.target)
                self.assertEqual(step.x[-1], slip.x[-1])
                self.assertFalse(np.array_equal(step.x, matched.x))
            for scene in ("step", "same_phase", "same_rate"):
                np.testing.assert_allclose(
                    trials["curved_" + scene].x - trials["linear_" + scene].x,
                    trials["curved_steady"].x - trials["linear_steady"].x,
                    atol=1e-7,
                )

    def test_blind_clean_step_and_phase(self):
        for fs in (10, 25):
            t = np.arange(12 * fs + 1) / fs
            elapsed = np.maximum(0, t - 10.8)
            for jump in (-8, 8):
                for delta, truth in (
                    (jump * elapsed, 48 + jump),
                    (1.2 * jump * (elapsed > 0), 48),
                ):
                    x = 0.3 * np.sin(np.pi / 30 * (48 * t + delta) + 0.4) + 0.02 * t
                    self.assertAlmostEqual(compete(t, x, 48, 42), truth)
                    self.assertTrue(math.isnan(compete(t, x, 48, math.nan)))
                    self.assertTrue(math.isnan(local(t, x, math.nan)))
                    self.assertEqual(compete(t[::-1], x, 48, 42), 42)
            self.assertTrue(math.isnan(local(t, np.zeros_like(t), 48)))
            self.assertEqual(local(t, 0.07 * np.sin(2 * np.pi * 0.8 * t), 48), 48)
            # When the early fit fails the frozen R4 policy passes the old report.
            self.assertEqual(compete(t, np.zeros_like(t), 48, 42), 42)

    def test_center_needs_support_in_both_halves(self):
        wave = np.sin(np.linspace(0, 12 * np.pi, 240))
        z = np.exp(1.4j * wave)
        self.assertTrue(stable(z + 2j))
        self.assertFalse(stable(z))
        self.assertFalse(stable(np.exp(0.2j * wave) + 2j))
        self.assertFalse(stable(z + np.repeat([1j, 2j], 120)))
        self.assertFalse(stable(np.full(240, np.nan)))

    def test_scoring_does_not_credit_foreign_sources(self):
        self.assertEqual(score(36, 36, 39), "H")
        self.assertEqual(score(37.5, 36, 39), "A")
        self.assertEqual(score(39, 36, 39), "F")
        self.assertEqual(score(39, math.nan, 39), "R")
        self.assertEqual(score(36, math.nan, 39), "C")
        self.assertEqual(score(38.00002, 36, math.nan), "W")
        self.assertEqual(score(math.nan, 36, 39), "-")
