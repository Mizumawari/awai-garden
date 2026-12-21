#!/usr/bin/env python3
"""実験11A ハッシュ固定マニフェスト生成。

生成器・評価器・DSL仕様・候補側・スモーク用シードの sha256 を固定する。
時刻など非決定的要素は含めない（再生成で同一ハッシュになる）。
本番では、未使用環境の生成規則・評価規則・本番シードを実行前に
この方式で固定し、実行後に照合する想定（スモークはその配管確認）。
"""
import hashlib
import json
import os

import candidates
import dsl
import evaluator
import protocol

HERE = os.path.dirname(os.path.abspath(__file__))
HASHED_FILES = ("dsl.py", "envgen.py", "evaluator.py", "candidates.py",
                "protocol.py", "commitment.py", "smoke.py")

# スモーク専用シード帯。本番シードはこの帯を除外して別途固定すること
# （重なり防止は運用規律であり、本番シード自体は未決）。
SMOKE_SEED_RANGE = (900000, 900999)
SMOKE_ENV_SEEDS = (900001, 900002, 900003)
SMOKE_CANDIDATE_SEED = 900101


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def build_manifest():
    files = {}
    for name in HASHED_FILES:
        with open(os.path.join(HERE, name), "rb") as f:
            files[name] = _sha256_bytes(f.read())
    spec = {"dsl_spec": dsl.DSL_SPEC, "eval_rules": evaluator.EVAL_RULES,
            "initial_sensors": candidates.initial_sensors(4),
            "human_sensor": candidates.human_sensor(4),
            "generation_budget": protocol.BUDGET,
            "fragment_len": protocol.FRAGMENT_LEN,
            "max_fragments": protocol.MAX_FRAGMENTS,
            "smoke_env_seeds": list(SMOKE_ENV_SEEDS),
            "smoke_candidate_seed": SMOKE_CANDIDATE_SEED,
            "smoke_seed_range": list(SMOKE_SEED_RANGE),
            "scoring": "NON-SCORING SMOKE ONLY"}
    spec_json = json.dumps(spec, sort_keys=True, ensure_ascii=False)
    return {"files_sha256": files,
            "spec": spec,
            "spec_sha256": _sha256_bytes(spec_json.encode("utf-8"))}


if __name__ == "__main__":
    print(json.dumps(build_manifest(), indent=2, ensure_ascii=False))
