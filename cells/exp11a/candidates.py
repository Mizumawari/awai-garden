#!/usr/bin/env python3
"""実験11A 候補生成側インターフェース。

【分離規律】このモジュールは envgen / evaluator を import しない
（テストで機械確認）。候補側が受け取るのは系列と、評価器が作る
見逃し事例の要約（ラベル種別なし）だけ。生成規則・正解ラベル・
評価定数はここから見えない。

比較群: A=固定（下記 INITIAL_SENSORS 10個を維持）/ B=ランダム候補 /
C=人間設計（下記 HUMAN_SENSOR を事前固定で追加）。
D（自己改善）・E（経験遮断）の生成は protocol.py のペイロードで
独立セッションが行い、ここでは実装しない。

初期センサー10個の設計方針（2026-12-21確定）: 現象タイプに直結する
高水準検出器は置かず、汎用統計量（差分・水準・移動平均・移動標準偏差・
発火間隔）×代表チャネルで構成する。閾値は生成パラメータに合わせて
調整しない汎用値とし、事前登録で固定する。追加候補は各群・各
エピソード最大1個、生成失敗・重複は再生成しない（protocol.py）。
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

def _var(ch):
    return {"op": "var", "channel": ch}


def _const(v):
    return {"op": "const", "value": v}


def _abs_gt(expr, v):
    return {"op": "or", "args": [
        {"op": "gt", "args": [expr, _const(v)]},
        {"op": "lt", "args": [expr, _const(-v)]}]}


def initial_sensors(n_channels):
    """A群が維持する初期センサー10個（事前固定）。n_channels>=4 前提。
    1-2: 1ステップ差分の急変 / 3-4: 水準の逸脱 / 5: 変動拡大 /
    6: 変動消失 / 7-8: 16ステップ差分の緩慢変化 / 9: 発火間隔の長期化 /
    10: 移動平均の持続逸脱。"""
    if n_channels < 4:
        raise ValueError("initial_sensors requires n_channels >= 4")
    diff1 = lambda ch: {"op": "diff", "lag": 1, "args": [_var(ch)]}
    diff16 = lambda ch: {"op": "diff", "lag": 16, "args": [_var(ch)]}
    sensors = [
        _abs_gt(diff1(0), 1.5),
        _abs_gt(diff1(1), 1.5),
        _abs_gt(_var(2), 2.0),
        _abs_gt(_var(3), 2.0),
        {"op": "gt", "args": [
            {"op": "rolling_std", "window": 16, "args": [_var(0)]},
            _const(0.8)]},
        {"op": "lt", "args": [
            {"op": "rolling_std", "window": 16, "args": [_var(1)]},
            _const(0.05)]},
        _abs_gt(diff16(0), 1.2),
        _abs_gt(diff16(2), 1.2),
        {"op": "ge", "args": [
            {"op": "count_since_last", "args": [
                {"op": "gt", "args": [_var(0), _const(1.0)]}]},
            _const(64)]},
        _abs_gt({"op": "rolling_mean", "window": 32, "args": [_var(3)]},
                1.0),
    ]
    for s in sensors:
        dsl.validate(s, n_channels)
    return sensors


def human_sensor(n_channels):
    """C群: 人間設計の汎用センサー1個（事前固定）。チャネル間比率の
    移動平均が1から大きく外れたら発火（関係性の変化を汎用に拾う）。"""
    expr = _abs_gt({"op": "rolling_mean", "window": 16, "args": [
        {"op": "ratio", "args": [_var(1), _var(0)]}]}, 2.0)
    dsl.validate(expr, n_channels)
    return expr
