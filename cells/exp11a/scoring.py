#!/usr/bin/env python3
"""実験11A 本番採点ハーネス（保持者開示前に固定する案）。

開示 JSON {params, eval_seeds, salt} を受け取り、まず
candidates_record.json のコミットメントと照合する。一致しない場合は
採点せず終了する。一致した場合のみ、長4800・評価シード30
（開示順に連続6件ずつ episode 0..4）で A/B/C/D/E を評価する。

事前固定する集計（SCORING.md 参照）:
- 主評価は未知事象（unknown_combination）の再現率。既知は未知を除く
  異常イベント（false_anomaly は含めない）。
- エピソード内は6シードの件数を合算（micro）、エピソード間は
  5エピソード平均（macro）。統計的独立単位はエピソード5件。
- 誤報率は既存 evaluator の定義（未対応アラーム数／対応窓外ステップ）
  を主とし、内訳として「窓外開始」と「窓内で未割当」を併記する。
  内訳で主判定を置き換えない。
- B は各エピソード1試行のみ。生成シードは開示値から導出せず
  本ファイルの定数で固定する。生成失敗・重複なら追加なし。
- salt は結果 JSON に含めない。
"""
import argparse
import hashlib
import json
import os
import statistics
import sys

import candidates
import commitment
import dsl
import envgen
import evaluator
import protocol

HERE = os.path.dirname(os.path.abspath(__file__))
LENGTH = 4800
N_EPISODES = 5
SEEDS_PER_EPISODE = 6
SMOKE_SEED_RANGE = (900000, 900999)
# B（ランダム）生成シード。開示前に固定し、評価シードからは導出しない。
B_CANDIDATE_SEEDS = (110100, 110101, 110102, 110103, 110104)
UNKNOWN_TYPE = "unknown_combination"
INT_RANGE_KEYS = ("event_gap", "event_len", "delay_lag", "false_spike_len")
FLOAT_RANGE_KEYS = ("abrupt_shift_mag", "slow_drift_rate",
                    "collapse_gain", "false_spike_mag")
PARAM_KEYS = {"noise_sd", "experience_seeds",
              *INT_RANGE_KEYS, *FLOAT_RANGE_KEYS}

SUCCESS = {
    "d_minus_e_unknown_recall_min": 0.10,
    "d_beats_e_episodes_min": 4,
    "d_false_alarm_worsening_vs_a_max": 0.01,
    "known_recall_drop_vs_a_max": 0.02,
}


class ScoringAbort(Exception):
    pass


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_disclosure(params, eval_seeds):
    """開示値の形を検証し、envgen へ適用する params dict を返す。"""
    if not isinstance(params, dict) or set(params) != PARAM_KEYS:
        raise ScoringAbort(
            f"params keys must be exactly {sorted(PARAM_KEYS)}")
    if not _is_number(params["noise_sd"]) or params["noise_sd"] <= 0:
        raise ScoringAbort("noise_sd must be a positive number")
    exp = params["experience_seeds"]
    if (not isinstance(exp, list) or len(exp) != N_EPISODES
            or any(not isinstance(s, int) or isinstance(s, bool)
                   for s in exp)):
        raise ScoringAbort("experience_seeds must be 5 integers")
    applied = {"noise_sd": float(params["noise_sd"])}
    for key in INT_RANGE_KEYS:
        v = params[key]
        if (not isinstance(v, (list, tuple)) or len(v) != 2
                or any(not isinstance(x, int) or isinstance(x, bool)
                       for x in v) or v[0] > v[1]):
            raise ScoringAbort(f"{key} must be [low, high] integers")
        applied[key] = (int(v[0]), int(v[1]))
    for key in FLOAT_RANGE_KEYS:
        v = params[key]
        if (not isinstance(v, (list, tuple)) or len(v) != 2
                or any(not _is_number(x) for x in v) or v[0] > v[1]):
            raise ScoringAbort(f"{key} must be [low, high] numbers")
        applied[key] = (float(v[0]), float(v[1]))
    if (not isinstance(eval_seeds, list)
            or len(eval_seeds) != N_EPISODES * SEEDS_PER_EPISODE
            or len(set(eval_seeds)) != len(eval_seeds)
            or any(not isinstance(s, int) or isinstance(s, bool)
                   for s in eval_seeds)):
        raise ScoringAbort("eval_seeds must be 30 unique integers")
    lo, hi = SMOKE_SEED_RANGE
    if any(lo <= s <= hi for s in eval_seeds):
        raise ScoringAbort("eval_seeds must exclude smoke range "
                           f"{lo}-{hi}")
    return applied


def generate_with_params(seed, length, applied_params):
    """manifest 固定済み envgen.py を書き換えず、実行時だけ
    _PARAMS を差し替えて生成し、必ず元に戻す。"""
    original = dict(envgen._PARAMS)
    try:
        envgen._PARAMS.clear()
        envgen._PARAMS.update(applied_params)
        return envgen.generate(seed, length)
    finally:
        envgen._PARAMS.clear()
        envgen._PARAMS.update(original)


def ast_sha256(expr):
    blob = json.dumps(expr, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_record(path=None):
    path = path or os.path.join(HERE, "candidates_record.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def arm_sensors(record):
    """各群・エピソードのセンサー集合と生成ログを返す。

    A: 初期10 / B: 初期10+ランダム1試行 / C: 初期10+人間設計1 /
    D・E: 初期10+固定済み候補1（ASTハッシュを記録と照合）。"""
    initial = candidates.initial_sensors(envgen.N_CHANNELS)
    arms = {arm: [] for arm in "ABCDE"}
    logs = {"B": [], "D": [], "E": []}
    for ep in range(N_EPISODES):
        arms["A"].append(list(initial))
        arms["C"].append(list(initial)
                         + [candidates.human_sensor(envgen.N_CHANNELS)])
        generated, trial_log = candidates.random_candidates(
            B_CANDIDATE_SEEDS[ep], envgen.N_CHANNELS, 1)
        accepted = None
        if generated:
            accepted, accept_log = protocol.accept_candidate(
                generated[0], envgen.N_CHANNELS, initial)
            trial_log = trial_log + [accept_log]
        logs["B"].append({"episode": ep,
                          "candidate_seed": B_CANDIDATE_SEEDS[ep],
                          "trial_log": trial_log,
                          "added": accepted is not None})
        arms["B"].append(list(initial)
                         + ([accepted] if accepted is not None else []))
        for arm in ("D", "E"):
            entries = [e for e in record[arm] if e["episode"] == ep]
            if len(entries) != 1:
                raise ScoringAbort(f"{arm} episode {ep}: record entries "
                                   f"= {len(entries)}")
            entry = entries[0]
            expr = entry["candidate_ast"]
            if ast_sha256(expr) != entry["candidate_ast_sha256"]:
                raise ScoringAbort(f"{arm} episode {ep}: AST hash mismatch")
            if entry["acceptance"]["status"] != "accepted":
                raise ScoringAbort(f"{arm} episode {ep}: not accepted")
            dsl.validate(expr, envgen.N_CHANNELS)
            logs[arm].append({"episode": ep,
                              "candidate_ast_sha256":
                                  entry["candidate_ast_sha256"],
                              "acceptance": entry["acceptance"]})
            arms[arm].append(list(initial) + [expr])
    return arms, logs


def detect(sensors, series):
    out = [False] * len(series[0])
    for expr in sensors:
        det = dsl.evaluate(expr, series)
        out = [a or b for a, b in zip(out, det)]
    return out


def evaluate_typed(detections, events):
    """evaluator.evaluate と同一の対応付けで、未知／既知別にも数える。

    対応付け: 統合アラームを各1回だけ使い、イベント順に窓内の
    最初のアラームを割り当てる（evaluator と同じ）。"""
    base = evaluator.evaluate(detections, events)
    alarms = evaluator.merge_alarms(detections)
    anomalies = [e for e in events if e["is_anomaly"]]
    used, matched_ids = set(), set()
    for e in anomalies:
        for i, (a, _) in enumerate(alarms):
            if (i not in used
                    and e["start"] - evaluator.MATCH_PRE <= a
                    <= e["start"] + evaluator.MATCH_POST):
                used.add(i)
                matched_ids.add(id(e))
                break

    def counts(pred):
        total = sum(1 for e in anomalies if pred(e))
        matched = sum(1 for e in anomalies
                      if pred(e) and id(e) in matched_ids)
        return matched, total

    unknown = counts(lambda e: e["type"] == UNKNOWN_TYPE)
    known = counts(lambda e: e["type"] != UNKNOWN_TYPE)
    # 誤報内訳: 未対応アラームの開始位置が異常対応窓内かどうか。
    in_window = [False] * len(detections)
    for e in anomalies:
        lo = max(0, e["start"] - evaluator.MATCH_PRE)
        hi = min(len(detections), e["start"] + evaluator.MATCH_POST + 1)
        for t in range(lo, hi):
            in_window[t] = True
    unmatched = [a for i, (a, _) in enumerate(alarms) if i not in used]
    fp_outside = sum(1 for a in unmatched if not in_window[a])
    fp_inside = len(unmatched) - fp_outside
    assert fp_outside + fp_inside == base["false_alarms"]
    return {
        "unknown_matched": unknown[0], "unknown_total": unknown[1],
        "known_matched": known[0], "known_total": known[1],
        "anomaly_matched": base["matched"],
        "anomaly_total": base["anomaly_events"],
        "alarms": base["alarms"],
        "false_alarms": base["false_alarms"],
        "false_alarms_outside_window": fp_outside,
        "false_alarms_inside_window_unassigned": fp_inside,
        "evaluable_steps": base["evaluable_steps"],
        "delays": base["delays"],
    }


def _ratio(num, den):
    return num / den if den else None


def aggregate_episode(rows):
    """1エピソード6シード分の件数を合算して指標化する。"""
    agg = {}
    for key in ("unknown_matched", "unknown_total", "known_matched",
                "known_total", "anomaly_matched", "anomaly_total",
                "alarms", "false_alarms", "false_alarms_outside_window",
                "false_alarms_inside_window_unassigned",
                "evaluable_steps"):
        agg[key] = sum(r[key] for r in rows)
    delays = [d for r in rows for d in r["delays"]]
    agg["unknown_recall"] = _ratio(agg["unknown_matched"],
                                   agg["unknown_total"])
    agg["known_recall"] = _ratio(agg["known_matched"], agg["known_total"])
    agg["recall"] = _ratio(agg["anomaly_matched"], agg["anomaly_total"])
    agg["false_alarm_rate"] = _ratio(agg["false_alarms"],
                                     agg["evaluable_steps"])
    agg["false_alarm_rate_outside_window"] = _ratio(
        agg["false_alarms_outside_window"], agg["evaluable_steps"])
    agg["false_alarm_rate_inside_window_unassigned"] = _ratio(
        agg["false_alarms_inside_window_unassigned"],
        agg["evaluable_steps"])
    agg["median_delay"] = statistics.median(delays) if delays else None
    return agg


def episode_mean(episodes, arm, key):
    vals = [episodes[ep][arm][key] for ep in range(N_EPISODES)]
    if any(v is None for v in vals):
        return None
    return sum(vals) / len(vals)


def judge(episodes):
    """issue #5 の探索的成功条件を機械判定する。判定不能は None。"""
    mean = {(arm, key): episode_mean(episodes, arm, key)
            for arm in "ABCDE"
            for key in ("unknown_recall", "known_recall",
                        "false_alarm_rate")}
    d_e = [episodes[ep]["D"]["unknown_recall"]
           - episodes[ep]["E"]["unknown_recall"]
           if episodes[ep]["D"]["unknown_recall"] is not None
           and episodes[ep]["E"]["unknown_recall"] is not None else None
           for ep in range(N_EPISODES)]

    def diff(a, b, key):
        if mean[(a, key)] is None or mean[(b, key)] is None:
            return None
        return mean[(a, key)] - mean[(b, key)]

    checks = {
        "d_minus_e_unknown_recall_episode_mean":
            diff("D", "E", "unknown_recall"),
        "d_beats_e_episodes":
            (sum(1 for v in d_e if v is not None and v > 0)
             if all(v is not None for v in d_e) else None),
        "d_minus_a_unknown_recall_episode_mean":
            diff("D", "A", "unknown_recall"),
        "d_minus_b_unknown_recall_episode_mean":
            diff("D", "B", "unknown_recall"),
        "d_minus_c_unknown_recall_episode_mean":
            diff("D", "C", "unknown_recall"),
        "d_false_alarm_worsening_vs_a":
            diff("D", "A", "false_alarm_rate"),
        "known_recall_drop_vs_a":
            (None if diff("A", "D", "known_recall") is None
             else diff("A", "D", "known_recall")),
    }
    conditions = {
        "primary_d_minus_e_at_least_10pt":
            None if checks["d_minus_e_unknown_recall_episode_mean"] is None
            else checks["d_minus_e_unknown_recall_episode_mean"]
            >= SUCCESS["d_minus_e_unknown_recall_min"],
        "d_beats_e_at_least_4_of_5":
            None if checks["d_beats_e_episodes"] is None
            else checks["d_beats_e_episodes"]
            >= SUCCESS["d_beats_e_episodes_min"],
        "d_beats_a_and_b_on_unknown_recall":
            None if (checks["d_minus_a_unknown_recall_episode_mean"]
                     is None
                     or checks["d_minus_b_unknown_recall_episode_mean"]
                     is None)
            else (checks["d_minus_a_unknown_recall_episode_mean"] > 0
                  and checks["d_minus_b_unknown_recall_episode_mean"] > 0),
        "false_alarm_worsening_within_1pt":
            None if checks["d_false_alarm_worsening_vs_a"] is None
            else checks["d_false_alarm_worsening_vs_a"]
            <= SUCCESS["d_false_alarm_worsening_vs_a_max"],
        "known_recall_drop_within_2pt":
            None if checks["known_recall_drop_vs_a"] is None
            else checks["known_recall_drop_vs_a"]
            <= SUCCESS["known_recall_drop_vs_a_max"],
    }
    if any(v is None for v in conditions.values()):
        verdict = "indeterminate"
    elif all(conditions.values()):
        verdict = "exploratory_success_conditions_met"
    else:
        verdict = "exploratory_success_conditions_not_met"
    return {"episode_means": {f"{arm}.{key}": mean[(arm, key)]
                              for arm in "ABCDE"
                              for key in ("unknown_recall", "known_recall",
                                          "false_alarm_rate")},
            "per_episode_d_minus_e_unknown_recall": d_e,
            "checks": checks, "conditions": conditions,
            "verdict": verdict,
            "note": "5エピソードはパイロット。成功でも一般化・正式採用には"
                    "追加の独立反復が要る（issue #5）。"}


def score(params, eval_seeds, salt, record=None, length=LENGTH):
    record = record if record is not None else load_record()
    applied = validate_disclosure(params, eval_seeds)
    committed = {k: record["commitment"][k]
                 for k in ("version", "commitment_sha256",
                           "n_eval_seeds")}
    if not commitment.verify_commitment(committed, params, eval_seeds,
                                        salt):
        raise ScoringAbort("commitment verification failed; not scoring")
    arms, logs = arm_sensors(record)
    episodes = []
    for ep in range(N_EPISODES):
        seeds = eval_seeds[ep * SEEDS_PER_EPISODE:
                           (ep + 1) * SEEDS_PER_EPISODE]
        rows = {arm: [] for arm in "ABCDE"}
        for seed in seeds:
            series, events = generate_with_params(seed, length, applied)
            for arm in "ABCDE":
                det = detect(arms[arm][ep], series)
                rows[arm].append(evaluate_typed(det, events))
        episodes.append({arm: aggregate_episode(rows[arm])
                         for arm in "ABCDE"})
    return {
        "experiment": "exp11a",
        "commitment_verified": True,
        "commitment_sha256": committed["commitment_sha256"],
        "length": length,
        "eval_seeds_by_episode": [
            eval_seeds[ep * SEEDS_PER_EPISODE:(ep + 1) * SEEDS_PER_EPISODE]
            for ep in range(N_EPISODES)],
        "params": params,
        "b_candidate_seeds": list(B_CANDIDATE_SEEDS),
        "generation_logs": logs,
        "episodes": episodes,
        "judgment": judge(episodes),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("disclosure",
                        help="JSON file with params/eval_seeds/salt")
    parser.add_argument("--out", default="scoring_result.json")
    args = parser.parse_args(argv)
    with open(args.disclosure, encoding="utf-8") as f:
        disclosure = json.load(f)
    try:
        result = score(disclosure["params"], disclosure["eval_seeds"],
                       disclosure["salt"])
    except (ScoringAbort, KeyError) as exc:
        print(f"ABORT: {exc}", file=sys.stderr)
        return 2
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(result["judgment"]["verdict"])
    print(json.dumps(result["judgment"]["checks"],
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
