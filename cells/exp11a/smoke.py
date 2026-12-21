#!/usr/bin/env python3
"""実験11A 非採点スモーク。

A（固定・単純閾値）と B（ランダム候補、固定シード）だけを短縮長
480ステップで流し、配管（生成→候補評価→採点計算→マニフェスト）が
通ることだけを確認する。

【重要】ここの数値は採点に使わない。本番長4800・本番シード・
比較群C/D/E・主評価（D−E未知再現率差）とは無関係。
スモーク専用シード帯 900000–900999 を使い、本番シードと重ねない。
"""
import json
import os

import candidates
import dsl
import envgen
import evaluator
import manifest as manifest_mod

SMOKE_LENGTH = 480
B_TRIALS = 20


def run_smoke():
    results = {"scoring": "NON-SCORING SMOKE ONLY - do not use for scoring",
               "length": SMOKE_LENGTH, "arms": {}}
    a_expr = candidates.candidate_a(envgen.N_CHANNELS)
    a_rows = []
    for seed in manifest_mod.SMOKE_ENV_SEEDS:
        series, events = envgen.generate(seed, SMOKE_LENGTH)
        det = dsl.evaluate(a_expr, series)
        r = evaluator.evaluate(det, events)
        a_rows.append({"env_seed": seed, "recall": r["recall"],
                       "false_alarm_rate": r["false_alarm_rate"],
                       "median_delay": r["median_delay"],
                       "anomaly_events": r["anomaly_events"],
                       "alarms": r["alarms"]})
    results["arms"]["A_fixed_threshold"] = a_rows
    b_candidates, trial_log = candidates.random_candidates(
        manifest_mod.SMOKE_CANDIDATE_SEED, envgen.N_CHANNELS, B_TRIALS)
    b_rows = []
    for idx, expr in enumerate(b_candidates):
        per_seed = []
        for seed in manifest_mod.SMOKE_ENV_SEEDS:
            series, events = envgen.generate(seed, SMOKE_LENGTH)
            det = dsl.evaluate(expr, series)
            r = evaluator.evaluate(det, events)
            per_seed.append({"env_seed": seed, "recall": r["recall"],
                             "false_alarm_rate": r["false_alarm_rate"]})
        b_rows.append({"candidate_index": idx, "per_seed": per_seed})
    results["arms"]["B_random"] = {
        "trials": B_TRIALS,
        "generated": len(b_candidates),
        "generation_failed": sum(1 for t in trial_log
                                 if t["status"] == "generation_failed"),
        "trial_log": trial_log,
        "candidates": b_rows}
    return results


if __name__ == "__main__":
    out = run_smoke()
    man = manifest_mod.build_manifest()
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "smoke_result.json"), "w",
              encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    with open(os.path.join(here, "manifest.json"), "w",
              encoding="utf-8") as f:
        json.dump(man, f, indent=2, ensure_ascii=False)
    print(out["scoring"])
    print("A:", json.dumps(out["arms"]["A_fixed_threshold"],
                           ensure_ascii=False))
    b = out["arms"]["B_random"]
    print("B: trials=%d generated=%d generation_failed=%d"
          % (b["trials"], b["generated"], b["generation_failed"]))
    print("spec_sha256:", man["spec_sha256"])
