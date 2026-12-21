#!/usr/bin/env python3
"""実験11A 合成環境生成器【評価側モジュール】。

候補生成側（candidates.py / 将来のD・E生成主体）はこのモジュールを
import してはならない。生成規則パラメータ _PARAMS と正解ラベルは
ここに隔離し、候補側へ渡るのは系列そのものと、評価器が作る
「見逃し事例の要約」（ラベル種別・パラメータを含まない）だけ。

現象タイプ: abrupt_shift（急変）/ slow_drift（緩慢変化）/
delayed_correlation（遅延相関の出現）/ relationship_collapse（関係性崩壊）/
disappearance（消失）/ false_anomaly（偽異常＝正解は非異常）/
unknown_combination（未知の組み合わせ＝2現象の重畳）。

注意: ここのパラメータ値はスモーク配管確認用の仮値であり、本番の
未使用環境の生成規則ではない。本番規則は開発主体から分離して別途
秘匿・ハッシュ固定する（未決事項）。
"""
import random

N_CHANNELS = 4
PHENOMENA = ("abrupt_shift", "slow_drift", "delayed_correlation",
             "relationship_collapse", "disappearance", "false_anomaly",
             "unknown_combination")

# 評価側のみが知る生成パラメータ（候補側インターフェースに露出しない）
_PARAMS = {
    "noise_sd": 0.3,
    "event_gap": (90, 160),
    "event_len": (25, 60),
    "abrupt_shift_mag": (2.5, 4.0),
    "slow_drift_rate": (0.04, 0.09),
    "delay_lag": (3, 8),
    "collapse_gain": (-1.0, -0.6),
    "false_spike_mag": (2.5, 4.0),
    "false_spike_len": (1, 3),
}


def _apply(series, rng, kind, start, length):
    """series（channel×time、破壊的更新）に現象を重ねる。"""
    n = len(series[0])
    end = min(n, start + length)
    ch = rng.randrange(N_CHANNELS)
    sign = rng.choice((-1.0, 1.0))
    if kind == "abrupt_shift":
        mag = sign * rng.uniform(*_PARAMS["abrupt_shift_mag"])
        for t in range(start, end):
            series[ch][t] += mag
    elif kind == "slow_drift":
        rate = sign * rng.uniform(*_PARAMS["slow_drift_rate"])
        for t in range(start, end):
            series[ch][t] += rate * (t - start + 1)
    elif kind == "delayed_correlation":
        other = (ch + 1 + rng.randrange(N_CHANNELS - 1)) % N_CHANNELS
        lag = rng.randint(*_PARAMS["delay_lag"])
        for t in range(start, end):
            if t - lag >= 0:
                series[other][t] += 0.9 * series[ch][t - lag]
    elif kind == "relationship_collapse":
        other = (ch + 1 + rng.randrange(N_CHANNELS - 1)) % N_CHANNELS
        gain = rng.uniform(*_PARAMS["collapse_gain"])
        for t in range(start, end):
            series[other][t] += gain * series[ch][t]
    elif kind == "disappearance":
        for t in range(start, end):
            series[ch][t] = 0.0
    elif kind == "false_anomaly":
        mag = sign * rng.uniform(*_PARAMS["false_spike_mag"])
        spike_end = min(end, start + rng.randint(*_PARAMS["false_spike_len"]))
        for t in range(start, spike_end):
            series[ch][t] += mag
    elif kind == "unknown_combination":
        sub = rng.sample([p for p in PHENOMENA
                          if p not in ("unknown_combination", "false_anomaly")], 2)
        for s in sub:
            _apply(series, rng, s, start, length)
    else:
        raise ValueError(kind)
    return end


def generate(seed, length):
    """(series, events) を返す。events は評価側だけが保持する正解ラベル。
    event: {start, end, type, is_anomaly}（end は排他）。"""
    rng = random.Random(seed)
    base = [0.0] * length
    level = 0.0
    for t in range(length):
        level += rng.gauss(0.0, 0.05)
        level *= 0.995
        base[t] = level
    series = [[base[t] + rng.gauss(0.0, _PARAMS["noise_sd"])
               for t in range(length)] for _ in range(N_CHANNELS)]
    for t in range(length):
        series[1][t] += 0.5 * series[0][t]
    events = []
    t = rng.randint(40, 80)
    kinds = list(PHENOMENA)
    rng.shuffle(kinds)
    i = 0
    while t < length - 30:
        kind = kinds[i % len(kinds)]
        i += 1
        ev_len = rng.randint(*_PARAMS["event_len"])
        end = _apply(series, rng, kind, t, ev_len)
        events.append({"start": t, "end": end, "type": kind,
                       "is_anomaly": kind != "false_anomaly"})
        t = end + rng.randint(*_PARAMS["event_gap"])
    return series, events
