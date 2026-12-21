#!/usr/bin/env python3
"""実験11A 評価器【評価側モジュール】。候補生成側は import 禁止。

対応窓・重複統合・誤報率分母は明示定数（実行前固定の対象）。
値はスモーク用仮値であり、本番事前登録で確定させる（未決事項）。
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
    """候補生成側（将来のD）へ渡してよい唯一の経験情報。
    見逃し区間周辺の系列断片のみ。現象タイプ・生成パラメータ・シード・
    正解ラベルは含めない（キー白名单でテスト固定）。"""
    out = []
    for e in missed_events:
        lo = max(0, e["start"] - context)
        hi = min(len(series[0]), e["end"] + context)
        out.append({"window_start": lo,
                    "series": [ch[lo:hi] for ch in series]})
    return out
