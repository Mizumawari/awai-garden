"""Run with python3 -m unittest discover -s cells -p test_retention_pairing.py."""
import unittest
from unittest.mock import patch

import retention_amplification_experiment as exp


class PairingTest(unittest.TestCase):
    def test_published_streams_survive_reordering(self):
        order = ["base", "layered", "iso", "iso_clone", "iso_recruit"]
        with patch.object(exp, "ARMS", order[::-1]):
            for i, arm in enumerate(order):
                for k in (28, 20):
                    self.assertEqual(exp.stream_seed(arm, 7, k), 7 * 15485863 + i * 977 + k)

    def test_only_iso_variants_share_initial_seed(self):
        for arm in exp.ARMS:
            ref = "iso" if arm.startswith("iso") else arm
            self.assertEqual(exp.stream_seed(arm, 2, 28, True), exp.stream_seed(ref, 2, 28))

    def test_pair_before_averaging(self):
        def run(d, c):
            return {"D_delayed": d, "C_novel": c}

        rows = exp.paired_deltas({
            "iso": [run(None, 1), run(0.5, 0)],
            "iso_clone": [run(1, 0), run(0.75, None)],
            "iso_recruit": [run(0, 1), run(0, 1)],
        }, [9, 3])
        self.assertEqual([r["D_delayed"] for r in rows], [None, None, 0.25, -0.5])
        self.assertEqual([r["C_novel"] for r in rows], [-1, 0, None, 1])
        self.assertEqual([r["seed"] for r in rows], [9, 9, 3, 3])
