#!/usr/bin/env python3
"""実験11A 非採点スモーク基盤のテスト。採点数値の主張は含まない。"""
import ast
import hashlib
import inspect
import json
import os
import unittest

import candidates
import commitment
import protocol
import dsl
import envgen
import evaluator
import manifest as manifest_mod
import smoke

HERE = os.path.dirname(os.path.abspath(__file__))
VAR0 = {"op": "var", "channel": 0}


def gt(a, v):
    return {"op": "gt", "args": [a, {"op": "const", "value": v}]}


class TestDSLReject(unittest.TestCase):
    def test_future_reference_rejected(self):
        expr = gt({"op": "shift", "lag": -1, "args": [VAR0]}, 0)
        with self.assertRaises(dsl.DSLReject):
            dsl.validate(expr, 4)

    def test_ops_limit_rejected(self):
        expr = gt(VAR0, 0)
        for _ in range(dsl.MAX_OPS):  # not を重ねて上限超過
            expr = {"op": "not", "args": [expr]}
        with self.assertRaises(dsl.DSLReject):
            dsl.validate(expr, 4)

    def test_history_limit_rejected(self):
        expr = gt({"op": "shift", "lag": dsl.MAX_HISTORY + 1,
                   "args": [VAR0]}, 0)
        with self.assertRaises(dsl.DSLReject):
            dsl.validate(expr, 4)
        # 合成でも超過する（shift 100 + rolling 40）
        expr = gt({"op": "rolling_mean", "window": 40, "args": [
            {"op": "shift", "lag": 100, "args": [VAR0]}]}, 0)
        with self.assertRaises(dsl.DSLReject):
            dsl.validate(expr, 4)

    def test_unknown_op_and_arbitrary_code_rejected(self):
        with self.assertRaises(dsl.DSLReject):
            dsl.validate({"op": "eval", "args": []}, 4)
        with self.assertRaises(dsl.DSLReject):
            dsl.validate("__import__('os').system('x')", 4)
        with self.assertRaises(dsl.DSLReject):
            dsl.validate(gt({"op": "var", "channel": 99}, 0), 4)
        with self.assertRaises(dsl.DSLReject):
            dsl.validate(gt(VAR0, float("inf")), 4)

    def test_non_bool_top_level_rejected(self):
        with self.assertRaises(dsl.DSLReject):
            dsl.validate(VAR0, 4)


class TestDSLEval(unittest.TestCase):
    def test_diff_and_threshold(self):
        series = [[0.0, 0.0, 5.0, 5.0]]
        expr = gt({"op": "diff", "lag": 1, "args": [VAR0]}, 1.0)
        self.assertEqual(dsl.evaluate(expr, series),
                         [False, False, True, False])

    def test_ratio_div_zero_is_undefined_not_fire(self):
        series = [[1.0, 1.0], [0.0, 2.0]]
        expr = gt({"op": "ratio", "args": [VAR0, {"op": "var", "channel": 1}]},
                  0.1)
        self.assertEqual(dsl.evaluate(expr, series), [False, True])

    def test_rolling_and_count_since_last(self):
        series = [[0.0, 2.0, 2.0, 2.0]]
        expr = gt({"op": "rolling_mean", "window": 2, "args": [VAR0]}, 1.5)
        self.assertEqual(dsl.evaluate(expr, series),
                         [False, False, True, True])
        expr = gt({"op": "count_since_last", "args": [gt(VAR0, 1.0)]}, 1)
        # 発火なし区間は飽和値128 > 1、発火直後は 0,1 で不発
        self.assertEqual(dsl.evaluate(expr, series),
                         [True, False, False, False])

    def test_deterministic(self):
        series, _ = envgen.generate(900001, 480)
        expr = candidates.candidate_a(envgen.N_CHANNELS)
        self.assertEqual(dsl.evaluate(expr, series),
                         dsl.evaluate(expr, series))


class TestEnvGen(unittest.TestCase):
    def test_deterministic_and_labels(self):
        s1, e1 = envgen.generate(900001, 480)
        s2, e2 = envgen.generate(900001, 480)
        self.assertEqual(s1, s2)
        self.assertEqual(e1, e2)
        self.assertEqual(len(s1), envgen.N_CHANNELS)
        self.assertTrue(all(len(ch) == 480 for ch in s1))
        for e in e1:
            self.assertIn(e["type"], envgen.PHENOMENA)
            self.assertEqual(e["is_anomaly"], e["type"] != "false_anomaly")

    def test_all_phenomena_appear_over_smoke_seeds(self):
        seen = set()
        for seed in range(900001, 900011):
            _, events = envgen.generate(seed, 4800)
            seen |= {e["type"] for e in events}
        self.assertEqual(seen, set(envgen.PHENOMENA))


class TestEvaluator(unittest.TestCase):
    def test_window_merge_and_denominator(self):
        det = [False] * 200
        det[102] = det[105] = True   # イベント100への対応（統合され1件）
        det[180] = True              # 誤報
        events = [{"start": 100, "end": 130, "type": "abrupt_shift",
                   "is_anomaly": True},
                  {"start": 150, "end": 153, "type": "false_anomaly",
                   "is_anomaly": False}]
        r = evaluator.evaluate(det, events)
        self.assertEqual(r["recall"], 1.0)
        self.assertEqual(r["alarms"], 2)
        self.assertEqual(r["false_alarms"], 1)
        self.assertEqual(r["median_delay"], 2)
        # 分母 = 200 - 窓[95,130]の36ステップ
        self.assertEqual(r["evaluable_steps"], 200 - 36)
        self.assertAlmostEqual(r["false_alarm_rate"], 1 / 164)

    def test_missed_summary_has_no_label_leak(self):
        series, events = envgen.generate(900001, 480)
        missed = [e for e in events if e["is_anomaly"]]
        summary = evaluator.make_missed_summary(series, missed)
        for item in summary:
            self.assertEqual(set(item), {"series"})
            for ch in item["series"]:
                self.assertEqual(len(ch), protocol.FRAGMENT_LEN)
        blob = json.dumps(summary)
        for leak in envgen.PHENOMENA + ("is_anomaly", "seed", "_PARAMS", "window_start"):
            self.assertNotIn(leak, blob)


class TestSeparation(unittest.TestCase):
    def test_candidates_module_imports_no_evaluator_side(self):
        with open(os.path.join(HERE, "candidates.py"),
                  encoding="utf-8") as f:
            tree = ast.parse(f.read())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertNotIn("envgen", imported)
        self.assertNotIn("evaluator", imported)
        self.assertNotIn("manifest", imported)

    def test_candidate_interface_takes_no_labels(self):
        # 候補側関数のシグネチャにラベル/イベント/シード(環境)引数が無い
        for fn in (candidates.candidate_a, candidates.random_candidates):
            params = set(inspect.signature(fn).parameters)
            self.assertFalse(params & {"events", "labels", "env_seed",
                                       "params"})


class TestSmokeAndManifest(unittest.TestCase):
    def test_smoke_runs_a_and_b_only(self):
        out = smoke.run_smoke()
        self.assertIn("NON-SCORING", out["scoring"])
        self.assertEqual(set(out["arms"]),
                         {"A_fixed_threshold", "B_random"})
        b = out["arms"]["B_random"]
        self.assertEqual(b["generated"] + b["generation_failed"],
                         b["trials"])
        for seed in manifest_mod.SMOKE_ENV_SEEDS:
            lo, hi = manifest_mod.SMOKE_SEED_RANGE
            self.assertTrue(lo <= seed <= hi)

    def test_manifest_hashes_recompute(self):
        man = manifest_mod.build_manifest()
        for name, digest in man["files_sha256"].items():
            with open(os.path.join(HERE, name), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(),
                                 digest)
        self.assertEqual(man, manifest_mod.build_manifest())  # 決定的


class TestInitialSensors(unittest.TestCase):
    def test_ten_sensors_valid_and_distinct(self):
        sensors = candidates.initial_sensors(envgen.N_CHANNELS)
        self.assertEqual(len(sensors), 10)
        canon = {protocol.canonical_ast(s) for s in sensors}
        self.assertEqual(len(canon), 10)
        for s in sensors:
            dsl.validate(s, envgen.N_CHANNELS)

    def test_human_sensor_valid_and_not_duplicate(self):
        h = candidates.human_sensor(envgen.N_CHANNELS)
        self.assertNotIn(protocol.canonical_ast(h),
                         {protocol.canonical_ast(s) for s in
                          candidates.initial_sensors(envgen.N_CHANNELS)})


class TestProtocol(unittest.TestCase):
    def _fragments(self):
        series, events = envgen.generate(900001, 480)
        missed = [e for e in events if e["is_anomaly"]]
        return evaluator.make_missed_summary(series, missed)

    def test_d_e_payloads_differ_only_in_experience(self):
        sensors = candidates.initial_sensors(4)
        frags = self._fragments()
        d = protocol.build_payload("D", 0, sensors, frags, 4)
        e = protocol.build_payload("E", 0, sensors, frags, 4)
        self.assertEqual(e["experience"], [])
        self.assertTrue(d["experience"])
        for k in protocol.PAYLOAD_KEYS - {"arm", "experience"}:
            self.assertEqual(d[k], e[k])
        self.assertNotEqual(protocol.payload_sha256(d),
                            protocol.payload_sha256(e))

    def test_forbidden_keys_rejected(self):
        bad = [{"series": [[0.0] * 128] * 4, "type": "abrupt_shift"}]
        with self.assertRaises(protocol.ProtocolViolation):
            protocol.sanitize_fragments(bad, 4)
        with self.assertRaises(protocol.ProtocolViolation):
            protocol.build_payload("X", 0, [], [], 4)

    def test_accept_candidate_rules(self):
        sensors = candidates.initial_sensors(4)
        accepted, log = protocol.accept_candidate(
            candidates.human_sensor(4), 4, sensors)
        self.assertIsNotNone(accepted)
        dup, log = protocol.accept_candidate(sensors[0], 4, sensors)
        self.assertIsNone(dup)
        self.assertEqual(log["status"], "generation_failed")
        bad, _ = protocol.accept_candidate({"op": "eval", "args": []}, 4,
                                           sensors)
        self.assertIsNone(bad)

    def test_protocol_imports_no_evaluator_side(self):
        for name in ("protocol.py", "commitment.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
            self.assertNotIn("envgen", imported)
            self.assertNotIn("evaluator", imported)


class TestCommitment(unittest.TestCase):
    def test_commit_and_verify(self):
        params = {"noise_sd": 0.3}
        seeds = [11, 22, 33]
        salt = "x" * 40
        c = commitment.make_commitment(params, seeds, salt)
        self.assertNotIn("noise_sd", json.dumps(c))
        self.assertTrue(commitment.verify_commitment(c, params, seeds, salt))
        self.assertFalse(commitment.verify_commitment(
            c, {"noise_sd": 0.4}, seeds, salt))
        self.assertFalse(commitment.verify_commitment(
            c, params, [11, 22, 34], salt))
        with self.assertRaises(ValueError):
            commitment.make_commitment(params, seeds, "short")
        with self.assertRaises(ValueError):
            commitment.make_commitment(params, [11, 11], salt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
