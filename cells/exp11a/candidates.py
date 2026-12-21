#!/usr/bin/env python3
"""実験11A 候補生成側インターフェース。

【分離規律】このモジュールは envgen / evaluator を import しない
（テストで機械確認）。候補側が受け取るのは系列と、評価器が作る
見逃し事例の要約（ラベル種別なし）だけ。生成規則・正解ラベル・
評価定数はここから見えない。

比較群: A=固定（初期センサー相当の単純閾値。ただし初期センサー10個の
具体定義は未定のため、これは配管確認用の単一代表）/
B=ランダム候補。C（人間設計）・D（自己改善）・E（経験遮断）は
スモークでは実装しない。
"""
import random

import dsl


def candidate_a(n_channels):
    """A: ch0 の1ステップ差分の絶対値が閾値超で発火（単純閾値）。"""
    diff = {"op": "diff", "lag": 1, "args": [{"op": "var", "channel": 0}]}
    return {"op": "or", "args": [
        {"op": "gt", "args": [diff, {"op": "const", "value": 1.5}]},
        {"op": "lt", "args": [diff, {"op": "const", "value": -1.5}]}]}


def _random_numeric(rng, n_channels, depth):
    if depth <= 0 or rng.random() < 0.35:
        if rng.random() < 0.7:
            return {"op": "var", "channel": rng.randrange(n_channels)}
        return {"op": "const", "value": round(rng.uniform(-3.0, 3.0), 3)}
    op = rng.choice(("shift", "diff", "ratio", "rolling_mean",
                     "rolling_std", "count_since_last"))
    if op in ("shift", "diff"):
        return {"op": op, "lag": rng.randint(1, 16),
                "args": [_random_numeric(rng, n_channels, depth - 1)]}
    if op in ("rolling_mean", "rolling_std"):
        return {"op": op, "window": rng.randint(2, 32),
                "args": [_random_numeric(rng, n_channels, depth - 1)]}
    if op == "ratio":
        return {"op": op, "args": [_random_numeric(rng, n_channels, depth - 1),
                                   _random_numeric(rng, n_channels, depth - 1)]}
    return {"op": op, "args": [_random_bool(rng, n_channels, depth - 1)]}


def _random_bool(rng, n_channels, depth):
    if depth > 0 and rng.random() < 0.3:
        op = rng.choice(("and", "or"))
        return {"op": op, "args": [_random_bool(rng, n_channels, depth - 1),
                                   _random_bool(rng, n_channels, depth - 1)]}
    return {"op": rng.choice(("gt", "lt")),
            "args": [_random_numeric(rng, n_channels, depth),
                     {"op": "const",
                      "value": round(rng.uniform(-2.0, 2.0), 3)}]}


def random_candidates(seed, n_channels, n_trials):
    """B: ランダム候補を n_trials 件試行する。生成失敗（DSL reject）も
    試行として記録し、成功した候補だけを返す。
    戻り値: (candidates, trial_log)"""
    rng = random.Random(seed)
    candidates, log = [], []
    for i in range(n_trials):
        expr = _random_bool(rng, n_channels, depth=2)
        try:
            info = dsl.validate(expr, n_channels)
        except dsl.DSLReject as exc:
            log.append({"trial": i, "status": "generation_failed",
                        "reason": str(exc)})
            continue
        log.append({"trial": i, "status": "generated", **info})
        candidates.append(expr)
    return candidates, log
