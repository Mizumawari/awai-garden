#!/usr/bin/env python3
"""採点ハーネスの配管テスト。数値は採点・結論に使わない。"""
import copy
import json
import unittest

import commitment
import envgen
import evaluator
import scoring

PARAMS = {
    "noise_sd": 0.3,
    "event_gap": [90, 160],
    "event_len": [25, 60],
    "abrupt_shift_mag": [2.5, 4.0],
    "slow_drift_rate": [0.04, 0.09],
    "delay_lag": [3, 8],
    "collapse_gain": [-1.0, -0.6],
    "false_spike_mag": [2.5, 4.0],
    "false_spike_len": [1, 3],
    "experience_seeds": [101, 102, 103, 104, 105],
}
SEEDS = list(range(200001, 200031))
SALT = "t" * 40


def fake_record(params=PARAMS, seeds=SEEDS, salt=SALT):
    record = scoring.load_record()
    record = copy.deepcopy(record)
    record["commitment"].update(
        commitment.make_commitment(params, seeds, salt))
    return record


class TestScoring(unittest.TestCase):
    def test_commitment_mismatch_aborts_before_scoring(self):
        with self.assertRaises(scoring.ScoringAbort):
            scoring.score(PARAMS, SEEDS, "wrong-" + SALT,
                          record=fake_record(), length=480)

    def test_smoke_seed_rejected(self):
        seeds = SEEDS[:-1] + [900001]
        with self.assertRaises(scoring.ScoringAbort):
            scoring.score(PARAMS, seeds, SALT,
                          record=fake_record(seeds=seeds), length=480)

    def test_params_restored_after_generation(self):
        before = dict(envgen._PARAMS)
        applied = scoring.validate_disclosure(PARAMS, SEEDS)
        applied["noise_sd"] = 9.9
        scoring.generate_with_params(200001, 480, applied)
        self.assertEqual(envgen._PARAMS, before)

    def test_false_alarm_decomposition_sums_to_original(self):
        # 観察者コメントの合成例: 窓内重複は元の定義では誤報に数える。
        det = [False] * 100
        det[50] = det[61] = True
        events = [{"start": 50, "end": 60, "type": "abrupt_shift",
                   "is_anomaly": True}]
        r = scoring.evaluate_typed(det, events)
        self.assertEqual(r["false_alarms"], 1)
        self.assertEqual(r["false_alarms_outside_window"], 0)
        self.assertEqual(r["false_alarms_inside_window_unassigned"], 1)
        self.assertEqual(r["evaluable_steps"], 64)

    def test_unknown_and_known_counts_partition_anomalies(self):
        series, events = envgen.generate(900001, 4800)
        det = [False] * 4800
        r = scoring.evaluate_typed(det, events)
        self.assertEqual(r["unknown_total"] + r["known_total"],
                         r["anomaly_total"])
        self.assertGreater(r["unknown_total"], 0)

    def test_full_pipeline_short_length(self):
        result = scoring.score(PARAMS, SEEDS, SALT,
                               record=fake_record(), length=480)
        self.assertTrue(result["commitment_verified"])
        self.assertEqual(len(result["episodes"]), 5)
        self.assertEqual(result["eval_seeds_by_episode"][0], SEEDS[:6])
        self.assertNotIn(SALT, json.dumps(result))
        for ep in result["episodes"]:
            self.assertEqual(set(ep), set("ABCDE"))
            for arm in "ABCDE":
                self.assertEqual(
                    ep[arm]["false_alarms"],
                    ep[arm]["false_alarms_outside_window"]
                    + ep[arm]["false_alarms_inside_window_unassigned"])
        self.assertIn(result["judgment"]["verdict"],
                      ("exploratory_success_conditions_met",
                       "exploratory_success_conditions_not_met",
                       "indeterminate"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
