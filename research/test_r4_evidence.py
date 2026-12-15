"""Reconstruct R4 claims independently from stream codes and disjoint I/Q cells."""

import csv
import unittest
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent / "campaign/r4"
METHODS = ("E", "adaptive", "piecewise", "competition")


def records(name):
    with (HERE / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def cohort(name, first, scenes):
    groups = {}
    for row in records(name):
        key = (int(row["seed"]), int(row["fs"]))
        group = groups.setdefault(row["scene"], {})
        if key in group:
            raise ValueError(f"Duplicate stream {key}")
        group[key] = row
    expected = {(i, fs) for i in range(first, first + 32) for fs in (10, 25)}
    if len(groups) != scenes or any(g.keys() != expected for g in groups.values()):
        raise ValueError("Incomplete paired cohort")
    return groups


def hits(group, methods=METHODS, index=2):
    return [sum(r[m][index] in "HA" for r in group.values()) for m in methods]


def late(group, method="competition"):
    return [
        sum(
            any(c in "CR" for c in r[method][2:])
            for (_, rate), r in group.items()
            if rate == fs
        )
        for fs in (10, 25)
    ]


class R4EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cohort("streams", 21000, 22)

    def test_native_and_port(self):
        parity = Counter()
        for scene, group in self.data.items():
            for key, row in group.items():
                for col in ("parity", "native", *METHODS):
                    self.assertEqual(len(row[col]), 8)
                for i, (gate, p) in enumerate(
                    zip(row["native"], row["parity"], strict=True)
                ):
                    parity[p] += 1
                    self.assertEqual(gate, "-" if p == "-" else "Y")
                    if gate == "-":
                        self.assertTrue(all(row[m][i] == "-" for m in METHODS))
                    self.assertEqual(p == "Y", row["adaptive"][i] != "-")
                    self.assertEqual(p == "Y", row["piecewise"][i] != "-")
                    if p != "Y":
                        self.assertEqual(row["competition"][i], "-")
                    absent = (
                        scene in ("replacement", "loud", "stop", "impulse")
                        or scene.startswith("off_")
                        or (scene == "restart" and i < 5)
                    )
                    for m in METHODS:
                        self.assertIn(row[m][i], "CR-" if absent else "HAWF-")
                if scene == "replacement":
                    for m in METHODS:
                        self.assertEqual(
                            row[m],
                            self.data["steady"][key][m].translate(
                                str.maketrans("HW", "RC")
                            ),
                        )
        self.assertEqual(parity, {"Y": 8543, "N": 1806, "-": 915})

    def test_changes_and_block_interval(self):
        for scene, expected in {
            "steady": [64, 64, 62, 63],
            "step": [0, 24, 48, 59],
            "slip": [49, 22, 22, 57],
            "smooth": [55, 15, 15, 64],
            "both": [0, 0, 16, 45],
            "weak10_step": [0, 11, 11, 1],
            "weak7_step": [0, 4, 4, 2],
        }.items():
            self.assertEqual(hits(self.data[scene]), expected)
        pairs = self.data["step"]
        net = []
        delta = Counter()
        for seed in range(21000, 21032):
            block = 0
            for fs in (10, 25):
                r = pairs[seed, fs]
                d = int(r["competition"][2] == "H") - int(r["piecewise"][2] == "H")
                delta[d] += 1
                block += d
            net.append(block)
        self.assertEqual((delta[1], delta[-1]), (14, 3))
        draws = np.random.default_rng(1347).choice(net, size=(4000, 32))
        limits = sorted(draws.sum(axis=1))
        self.assertEqual((limits[99], limits[3899]), (2, 21))
        for amplitude, n in ((4, 5), (7, 49), (10, 55)):
            self.assertEqual(hits(self.data[f"weak{amplitude}"])[-2:], [n, n])
        self.assertEqual(hits(self.data["weak4_step"]), [0] * 4)

    def test_late_reports_and_sources(self):
        for scene in ("stop", "impulse"):
            self.assertEqual(late(self.data[scene]), [0, 0])
        loud = self.data["loud"]
        self.assertEqual(late(loud), [26, 21])
        self.assertEqual(late(loud, "piecewise"), [32, 32])
        self.assertEqual(
            [sum(r["competition"][i] == "C" for r in loud.values()) for i in range(8)],
            [63, 2, 1, 0, 0, 42, 15, 5],
        )
        self.assertEqual(
            [hits(self.data["restart"], index=i)[-1] for i in (5, 6, 7)], [51, 30, 11]
        )
        for gap, expected in {"equal": 64, "near": 53, "apart": 41}.items():
            self.assertEqual(sum(late(self.data["off_" + gap])), expected)
        self.assertEqual(
            sum(r["competition"][2] == "A" for r in self.data["on_near"].values()), 13
        )
        self.assertEqual(sum(late(self.data["replacement"])), 64)

    def test_transfer_and_nuisance(self):
        transfer = cohort("transfer", 23000, 8)
        drift = cohort("drift", 25000, 12)
        for group in drift.values():
            for row in group.values():
                if row["competition"] == "-":
                    self.assertEqual(row["slow"], "-")
        for group in transfer.values():
            for row in group.values():
                if row["native"] == "0":
                    self.assertTrue(all(row[m] == "-" for m in METHODS))

        def counts(data, kind, method):
            return [
                hits(data[kind + "_" + s], (method,), 0)[0]
                for s in ("step", "same_phase", "same_rate", "steady")
            ]

        self.assertEqual(counts(transfer, "linear", "competition"), [57, 55, 55, 63])
        self.assertEqual(counts(transfer, "curved", "competition"), [13, 14, 20, 60])
        for kind, before, after in (
            ("slow", [15, 20, 19, 61], [47, 49, 53, 62]),
            ("chirp", [17, 19, 20, 59], [18, 30, 26, 55]),
            ("linear", [60, 55, 59, 63], [60, 55, 59, 63]),
        ):
            self.assertEqual(counts(drift, kind, "competition"), before)
            self.assertEqual(counts(drift, kind, "slow"), after)

    def test_local_gate(self):
        groups = cohort("local", 24000, 13)
        for group in groups.values():
            for row in group.values():
                for before, after in zip(row["piecewise"], row["local"], strict=True):
                    self.assertIn(after, ("-", before))
        self.assertEqual(late(groups["loud"], "local"), [9, 0])
        self.assertEqual(late(groups["colored"], "local"), [14, 16])
        self.assertEqual(
            hits(groups["weak10_step"], ("piecewise", "competition", "local")),
            [7, 0, 7],
        )
        self.assertEqual(
            sum(r["local"][2] == "W" for r in groups["weak10_step"].values()), 54
        )
        self.assertEqual(hits(groups["restart"], ("local",), 7), [8])

    def test_recovered_doubles_are_not_omissions(self):
        rows = records("iq")
        index = {
            (r["arc"], r["sigma"], r["geometry"], r["method"], r["variant"]): r
            for r in rows
        }
        self.assertEqual(len(index), len(rows))
        self.assertEqual(len(index), 240)
        for key, row in index.items():
            raw = index[(*key[:-1], "raw")]
            self.assertEqual(
                sum(int(row[f]) for f in ("reported", "withheld", "native_rejected")),
                48,
            )
            self.assertEqual(
                int(row["hits"]),
                int(raw["hits"]) + int(row["gained"]) - int(row["lost"]),
            )
            self.assertLessEqual(
                int(row["rescued"]) + int(row["double_suppressed"]), int(raw["doubled"])
            )
            if key[-1] == "conditional" and key[2] == "direct":
                self.assertEqual(row["lost"], "0")
            if key[-1] == "conditional" and key[0] == "still":
                self.assertEqual(row["new_reports"], "0")

        def total(angle, variant, field):
            return sum(
                int(index["wide", sigma, angle, "adaptive", variant][field])
                for sigma in ("0.008", "0.055")
            )

        for angle, n in (("105", 93), ("115", 0), ("125", 0)):
            self.assertEqual(total(angle, "raw", "doubled"), n)
            self.assertEqual(total(angle, "conditional", "rescued"), n)
            self.assertEqual(total(angle, "conditional", "hits"), 96)
        self.assertEqual(total("drift", "conditional", "native_rejected"), 96)
        self.assertEqual(total("drift", "always", "hits"), 96)
        self.assertEqual(
            index["short", "0.055", "direct", "adaptive", "always"]["lost"], "43"
        )
