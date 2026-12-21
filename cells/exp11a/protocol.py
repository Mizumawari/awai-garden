#!/usr/bin/env python3
"""実験11A D/E生成プロトコル。

envgen / evaluator を import しない。D（自己改善）とE（経験遮断）の
入力差を見逃し経験の有無だけに限定するための機械的境界:

- ペイロードは白名单キーだけ。現象タイプ・生成パラメータ・シード・
正解ラベル・絶対位置（window_start）は含めない。
- 見逃し断片は固定長・固定上限件数・3桁量子化済みのものだけ受ける
（長さや件数からイベント長・総数が漏れるのを防ぐ）。
- D/Eで同一テンプレート・同一試行回数（各エピソード1回、再生成なし）・
同一出力形式（DSL AST dict 1個）。Eは experience=[] を明示する。
- 生成失敗（DSL reject・重複・形式不正）も試行として記録し、
そのエピソードの追加候補は無しになる（成功まで再生成しない）。
"""
import hashlib
import json

import dsl

FRAGMENT_LEN = 128  # 見逃し断片の固定長（=履歴上限）
MAX_FRAGMENTS = 8  # Dへ渡す断片の上限件数
QUANTIZE_DIGITS = 3
ATTEMPTS_PER_EPISODE = 1  # D/E/B共通。失敗しても再生成しない
MAX_ADDITIONS = 1  # 各群・各エピソードの追加候補上限

PAYLOAD_KEYS = {"arm", "episode", "dsl_spec", "initial_sensors",
                "experience", "output_contract", "budget"}
FORBIDDEN_KEYS = {"type", "is_anomaly", "seed", "env_seed", "params",
                  "_PARAMS", "window_start", "start", "end", "events",
                  "labels", "recall", "false_alarm_rate", "score"}

OUTPUT_CONTRACT = ("Return exactly one DSL AST as a JSON object. "
                   "No prose, no code, no external references.")
BUDGET = {"attempts": ATTEMPTS_PER_EPISODE,
          "max_additions": MAX_ADDITIONS,
          "max_ops": dsl.MAX_OPS, "max_history": dsl.MAX_HISTORY}


class ProtocolViolation(ValueError):
    """ペイロード・候補がプロトコルに違反した。"""


def _check_no_forbidden(obj, path="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_KEYS:
                raise ProtocolViolation(f"forbidden key {k!r} at {path}")
            _check_no_forbidden(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _check_no_forbidden(v, f"{path}[{i}]")


def sanitize_fragments(fragments, n_channels):
    """見逃し断片を固定形に整える。形が違うものは受け付けない
    （評価側 make_missed_summary の出力をそのまま通す想定）。"""
    if not isinstance(fragments, list):
        raise ProtocolViolation("fragments must be a list")
    out = []
    for frag in fragments[:MAX_FRAGMENTS]:
        if not isinstance(frag, dict) or set(frag) != {"series"}:
            raise ProtocolViolation("fragment must have only 'series' key")
        series = frag["series"]
        if len(series) != n_channels or any(
                len(ch) != FRAGMENT_LEN for ch in series):
            raise ProtocolViolation(
                f"fragment must be {n_channels}x{FRAGMENT_LEN}")
        out.append({"series": [[round(float(x), QUANTIZE_DIGITS)
                                for x in ch] for ch in series]})
    _check_no_forbidden(out)
    return out


def build_payload(arm, episode, initial_sensors, missed_fragments,
                  n_channels):
    """D/E共通テンプレートの生成ペイロードを作る。
    arm='D' のみ見逃し断片を含み、arm='E' は experience=[] 固定。
    それ以外の全フィールドは両群で同一。"""
    if arm not in ("D", "E"):
        raise ProtocolViolation(f"arm must be D or E: {arm!r}")
    experience = (sanitize_fragments(missed_fragments, n_channels)
                  if arm == "D" else [])
    payload = {"arm": arm, "episode": episode, "dsl_spec": dsl.DSL_SPEC,
               "initial_sensors": initial_sensors,
               "experience": experience,
               "output_contract": OUTPUT_CONTRACT, "budget": BUDGET}
    if set(payload) != PAYLOAD_KEYS:
        raise ProtocolViolation("payload key set drifted from whitelist")
    _check_no_forbidden({k: v for k, v in payload.items()
                         if k != "experience"})
    return payload


def payload_sha256(payload):
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def canonical_ast(expr):
    return json.dumps(expr, sort_keys=True, ensure_ascii=False)


def accept_candidate(expr, n_channels, existing_sensors):
    """生成候補1件の採否を機械判定する。戻り値 (accepted, log)。
    reject・既存センサーとの完全重複は生成失敗として記録し、
    追加候補は無し（再生成しない）。"""
    try:
        info = dsl.validate(expr, n_channels)
    except dsl.DSLReject as exc:
        return None, {"status": "generation_failed", "reason": str(exc)}
    if canonical_ast(expr) in {canonical_ast(s) for s in existing_sensors}:
        return None, {"status": "generation_failed",
                      "reason": "duplicate of existing sensor"}
    return expr, {"status": "accepted", **info}
