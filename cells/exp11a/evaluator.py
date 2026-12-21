#!/usr/bin/env python3
"""実験11A 評価器【評価側モジュール】。候補生成側は import 禁止。

対応窓・重複統合・誤報率分母は明示定数（実行前固定の対象）。
2026-12-21に本番値として確定（対応窓 -5..+30、統合gap10、
誤報率分母=対応窓外ステップ）。変更は事前登録の改訂として記録する。
"""
import statistics

MATCH_PRE = 5
MATCH_POST = 30
MERGE_GAP = 10
EVAL_RULES = {"match_pre": MATCH_PRE, "match_post": MATCH_POST,
              "merge_gap": MERGE_GAP,
              "false_alarm_denominator":
                  "steps outside every anomaly match window",
              "recall": "matched anomaly events / anomaly events",
              "delay": "first merged alarm start - event start (matched only)"}


def merge_alarms(detections):
    """発火列を MERGE_GAP で統合し [(start, end_exclusive), ...] を返す。"""
    alarms, start, last = [], None, None
    for t, fired in enumerate(detections):
        if not fired:
            continue
        if start is None:
            start = last = t
        elif t - last <= MERGE_GAP:
            last = t
        else:
            alarms.append((start, last + 1))
            start = last = t
    if start is not None:
        alarms.append((start, last + 1))
    return alarms


def evaluate(detections, events):
    """再現率・誤報率・検知遅延を返す。false_anomaly は異常に数えず、
    そこでの発火は（対応窓外なら）誤報として数える。"""
    alarms = merge_alarms(detections)
    anomalies = [e for e in events if e["is_anomaly"]]
    in_window = [False] * len(detections)
    for e in anomalies:
        lo = max(0, e["start"] - MATCH_PRE)
        hi = min(len(detections), e["start"] + MATCH_POST + 1)
        for t in range(lo, hi):
            in_window[t] = True
    matched, delays, used, missed = 0, [], set(), []
    for e in anomalies:
        hit = None
        for i, (a, _) in enumerate(alarms):
            if i not in used and e["start"] - MATCH_PRE <= a <= e["start"] + MATCH_POST:
                hit = i
                break
        if hit is None:
            missed.append(e)
        else:
            used.add(hit)
            matched += 1
            delays.append(alarms[hit][0] - e["start"])
    fp = len(alarms) - len(used)
    evaluable = sum(1 for w in in_window if not w)
    return {
        "anomaly_events": len(anomalies),
        "matched": matched,
        "recall": matched / len(anomalies) if anomalies else None,
        "alarms": len(alarms),
        "false_alarms": fp,
        "evaluable_steps": evaluable,
        "false_alarm_rate": fp / evaluable if evaluable else None,
        "median_delay": statistics.median(delays) if delays else None,
        "delays": delays,
        "missed_events": missed,
    }


def make_missed_summary(series, missed_events, context=40):
    """候補生成側（D）へ渡してよい唯一の経験情報。

    漏洩防止（2026-12-21確定）:
    - キーは {"series"} のみ。現象タイプ・パラメータ・シード・
      正解ラベル・絶対位置（window_start）は含めない。
    - 断片は固定長 FRAGMENT_LEN=128。イベント長・総数が長さや
      件数から漏れないよう、件数は上限8で打ち切る。
    - 値は3桁に量子化し、順序は断片ハッシュ順（時系列順を渡さない）。
    開始位置は start-context に固定し、不足分は系列端で切り詰めず
    開始位置をずらして固定長を保つ。"""
    import hashlib
    import json as _json
    frag_len, max_frags = 128, 8
    n = len(series[0])
    out = []
    for e in missed_events[:max_frags]:
        lo = max(0, min(e["start"] - context, n - frag_len))
        frag = {"series": [[round(float(x), 3) for x in ch[lo:lo + frag_len]]
                           for ch in series]}
        out.append(frag)
    out.sort(key=lambda f: hashlib.sha256(
        _json.dumps(f, sort_keys=True).encode()).hexdigest())
    return out
