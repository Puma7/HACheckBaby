"""Audit R2 claims independently of its scoring code and CSV digests."""

import csv
import math
import unittest
from pathlib import Path

import numpy as np

from campaign.adaptive import run, weak

HERE = Path(__file__).parent / "campaign" / "adaptive"
TARGETS = (
    "steady",
    "ramp",
    "reversal",
    "step",
    "neighbor",
    "amplitude",
    "impulses",
    "crossing",
    "late_flip",
    "gap",
    "weak",
    "reflector",
)
CONTROLS = ("pause", "noise", "swapped", "stop_impulse")


class EvidenceTest(unittest.TestCase):
    def test_paired_claims_from_disjoint_scenes(self):
        # Count each window once. Rate, bias and total rows overlap the scenes.
        with (HERE / "summary.csv").open(encoding="utf-8", newline="") as stream:
            rows = {}
            for row in csv.DictReader(stream):
                if row["split"] == "eval":
                    key = row["group"], row["method"]
                    self.assertNotIn(key, rows)
                    rows[key] = row

        per_scene = 32 * 2 * 5
        for method in ("E", "recent_E", "line", "joint", "agree", "adaptive"):
            for scene in TARGETS + CONTROLS:
                row = rows[scene, method]
                reports = int(row["reported"])
                self.assertEqual(int(row["windows"]), per_scene)
                self.assertEqual(reports + int(row["withheld"]), per_scene)
                self.assertLessEqual(reports, int(row["native_accepted"]))
                if scene in CONTROLS:
                    self.assertEqual(row["within2"], "")
                    self.assertEqual(row["wrong"], "")
                    continue
                hits = int(row["within2"])
                self.assertEqual(hits + int(row["wrong"]), reports)
                for ref in ("E", "line"):
                    delta = hits - int(rows[scene, ref]["within2"])
                    self.assertEqual(
                        delta, int(row["gained_" + ref]) - int(row["lost_" + ref])
                    )
            self.assertEqual(int(rows["swapped", method]["reported"]), per_scene)
            self.assertEqual(int(rows["late_flip", method]["wrong"]), per_scene)
            self.assertEqual(int(rows["reflector", method]["native_accepted"]), 0)
            for col in ("windows", "native_accepted", "reported", "withheld"):
                total = sum(int(rows[scene, method][col]) for scene in CONTROLS)
                self.assertEqual(total, int(rows["controls", method][col]))
            for col in (
                "windows",
                "native_accepted",
                "within2",
                "wrong",
                "withheld",
                "gained_E",
                "lost_E",
            ):
                total = sum(int(rows[scene, method][col]) for scene in TARGETS)
                self.assertEqual(total, int(rows["targets", method][col]))

        self.assertEqual(int(rows["targets", "E"]["within2"]), 1708)
        totals = rows["targets", "adaptive"]
        keys = ("windows", "within2", "wrong", "withheld", "gained_E", "lost_E")
        self.assertEqual(
            tuple(int(totals[k]) for k in keys), (3840, 2123, 780, 937, 570, 155)
        )
        # Post-hoc sensitivity check. Two scenes account for 412 of 415 net hits.
        rest = set(TARGETS) - {"step", "reversal"}
        hits = [
            sum(int(rows[s, m]["within2"]) for s in rest) for m in ("E", "adaptive")
        ]
        self.assertEqual(hits, [1568, 1571])

    def test_identity_controls_are_identical_before_scoring(self):
        for generate, seed, original, copy in (
            (run.trace, 10001, "steady", "swapped"),
            (weak.trace, 11001, "weak", "copy"),
        ):
            for fs in (10, 25):
                a = generate(seed, fs, original, "neg_up")
                b = generate(seed, fs, copy, "neg_up")
                self.assertTrue(math.isfinite(a.target) and math.isnan(b.target))
                np.testing.assert_array_equal(a.time, b.time)
                np.testing.assert_array_equal(a.x, b.x)

    def test_step_labels_match_injected_phase(self):
        # Recover phase from the full pre-step waveform, independent of generator
        # internals. Physical sampling is uniform, reception timestamps jitter.
        for fs in (10, 25):
            for seed in (10000, 10006):
                steady = run.trace(seed, fs, "steady", "none")
                noise = run.trace(seed, fs, "noise", "none").x.astype(float)
                t = np.arange(len(noise)) / fs
                for generate, scene, start, gain in (
                    (run.trace, "step", 9.0, 0.32),
                    (run.trace, "late_flip", 11.6, 0.32),
                    (weak.trace, "step_drop", 10.8, 0.07),
                ):
                    sample = generate(seed, fs, scene, "none")
                    self.assertAlmostEqual(abs(sample.target - steady.target), 8)
                    before = t <= start
                    np.testing.assert_array_equal(sample.x[before], steady.x[before])
                    omega = 2 * np.pi * steady.target / 60
                    angle = omega * (t[before] - start)
                    basis = np.column_stack((np.sin(angle), np.cos(angle)))
                    clean = sample.x - noise
                    coef = np.linalg.lstsq(basis, clean[before], rcond=None)[0]
                    np.testing.assert_allclose(clean[before], basis @ coef, atol=1e-6)
                    phase = np.arctan2(coef[1], coef[0])
                    after = 2 * np.pi * sample.target / 60 * (t[~before] - start)
                    np.testing.assert_allclose(
                        clean[~before], gain * np.sin(after + phase), atol=1e-6
                    )
