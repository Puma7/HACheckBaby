"""Numerical, rejection and scoring checks on generated signals only."""

import unittest

import numpy as np

from benchmark import summary, trace
from estimators import METHODS, Tracker, dpss, estimate, fit_scores, valid_window


class NumericalTests(unittest.TestCase):
    def test_clean_off_grid_tone(self):
        for fs in (10, 20, 25):
            t = np.arange(12 * fs + 1) / fs
            x = 0.35 * np.sin(2 * np.pi * 0.731 * t) + 1 + 0.003 * t
            outputs = estimate(t, x, 12, Tracker())
            self.assertEqual(set(outputs), set(METHODS))
            for method, frequency in outputs.items():
                with self.subTest(fs=fs, method=method):
                    self.assertLess(abs(frequency - 0.731), 0.05)
            self.assertAlmostEqual(outputs["time_fit"], 0.731, delta=1e-4)
            self.assertAlmostEqual(outputs["hann_grid"], 0.74)

    def test_fit_matches_independent_least_squares(self):
        t, x, _ = trace("neighbor", 10, 3)
        t, x = t[:121], x[:121]
        x = x + 123.0 + 1.8 * t
        for hann in (False, True):
            root = (
                np.sin(np.pi * (t - t[0]) / (t[-1] - t[0])) if hann else np.ones_like(t)
            )
            design = np.column_stack((np.ones_like(t), t)) * root[:, None]
            _, sse0, *_ = np.linalg.lstsq(design, x * root, rcond=None)
            frequencies = [0.34, 0.58, 0.91, 1.4]
            scores, amps = fit_scores(t, x, frequencies, hann)
            for i, f in enumerate(frequencies):
                phase = 2 * np.pi * f * t
                full = np.column_stack(
                    (design, root * np.cos(phase), root * np.sin(phase))
                )
                beta, sse, *_ = np.linalg.lstsq(full, x * root, rcond=None)
                self.assertAlmostEqual(scores[i], 1 - sse[0] / sse0[0], places=9)
                self.assertAlmostEqual(amps[i], np.linalg.norm(beta[2:]), places=9)

    def test_dpss_basis_and_concentration(self):
        seq = dpss(64)
        np.testing.assert_allclose(seq @ seq.T, np.eye(3), atol=1e-12)
        i = np.arange(64)
        k = np.sinc((i[:, None] - i) / 16) / 16
        weights = seq @ k @ seq.T
        eig = weights.diagonal()
        np.testing.assert_allclose(weights, np.diag(eig), atol=1e-12)
        self.assertTrue(np.all(np.diff(eig) < 0))
        self.assertTrue(0.95 < eig[-1] < eig[0] <= 1)
        with self.assertRaises(ValueError):
            dpss(64, nw=32)

    def test_tracker_erases_history_after_loss(self):
        tracker = Tracker()
        self.assertEqual(tracker.observe(12, 0.63), 0.63)
        self.assertTrue(0.63 < tracker.observe(14, 0.69) < 0.69)
        self.assertTrue(np.isnan(tracker.observe(16, np.nan)))
        self.assertEqual(tracker.observe(18, 1.1), 1.1)
        self.assertEqual(tracker.observe(24, 0.65), 0.65)


class RejectionTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(121) / 10
        self.x = 0.29 * np.sin(2 * np.pi * 0.85 * self.t)
        self.tracker = Tracker()

    def assert_rejected(self, t, x, at):
        self.tracker.observe(10, 0.63)
        outputs = estimate(t, x, at, self.tracker)
        self.assertTrue(all(np.isnan(v) for v in outputs.values()))
        self.assertIsNone(self.tracker.last)

    def test_bad_timing(self):
        for at in (11.99, 12.2, np.nan):
            self.assert_rejected(self.t, self.x, at)
        for value in (self.t[4], self.t[4] - 0.01, np.inf):
            t = self.t.copy()
            t[5] = value
            self.assert_rejected(t, self.x, 12)
        self.assert_rejected(self.t[::2], self.x[::2], 12)
        self.assert_rejected(self.t, self.x[:-1], 12)

    def test_nonfinite_or_unusable_signal(self):
        self.assert_rejected(self.t, np.zeros_like(self.x), 12)
        self.assert_rejected(self.t, self.x / 5, 12)
        x = self.x.copy()
        x[66] = np.nan
        self.assert_rejected(self.t, x, 12)

    def test_gap_requires_full_reacquisition(self):
        t, x, _ = trace("gap", 20, 7)
        for at in (16, 18, 20, 22, 24, 26, 28, 30):
            use = (t >= at - 12) & (t <= at)
            # At 28 s, the gap has left the trailing window apart from one
            # missing boundary sample, within the 150 ms span tolerance.
            self.assertEqual(bool(valid_window(t[use], x[use], at)), at >= 28)
            if at < 28:
                self.assert_rejected(t[use], x[use], at)


class ExperimentTests(unittest.TestCase):
    def test_different_sources_can_be_indistinguishable(self):
        t, x, present = trace("steady", 20, 3)
        stamp, other, absent = trace("impostor", 20, 3)
        np.testing.assert_array_equal(stamp, t)
        np.testing.assert_array_equal(other, x)
        self.assertTrue(np.isfinite(present).all())
        self.assertTrue(np.isnan(absent).all())

    def test_alias_is_a_failure_control(self):
        for fs in (10, 20, 25):
            t, x, rate = trace("alias", fs, 2)
            self.assertTrue(np.isnan(rate).all())
            f = estimate(t[t <= 12], x[t <= 12], 12, Tracker())["hann_peak"]
            if fs == 10:
                self.assertAlmostEqual(f, 0.50, delta=0.01)
            else:
                self.assertTrue(np.isnan(f))

    def test_metrics_keep_abstentions_and_negatives(self):
        rows = [("a", 10, 0, 12, m, 30, 31) for m in METHODS]
        for m in METHODS:
            rows.append(("a", 10, 0, 14, m, 30, 33 if m == "time_fit" else np.nan))
            rows.append(("b", 10, 0, 12, m, np.nan, 31))
            rows.append(("b", 10, 0, 14, m, np.nan, np.nan))
        groups = {(r["scene"], r["method"]): r for r in summary(rows)}
        a = groups["ALL", "time_fit"]
        self.assertEqual((a["shared_n"], a["shared_mae"]), (1, 1.0))
        self.assertEqual((a["mae"], a["p95"]), (2.0, 3.0))
        self.assertEqual((a["false_positive"], a["absent_windows"]), (1, 2))
        self.assertEqual(groups["a", "kalman"]["coverage_pct"], 50.0)
        self.assertIsNone(groups["b", "kalman"]["coverage_pct"])
        self.assertIsNone(groups["b", "kalman"]["mae"])


if __name__ == "__main__":
    unittest.main()
