#!/usr/bin/env python3
"""milieuシャドウ運転 v0: hookログから決定論的にリプレイして並記する。

本番の発火挙動は変えない。新しい器（常駐・増幅段）は足さず、
既存hookログ（awai-flag / awai-stir-sensor / awai-world-pulse）を
SHADOW_START 以降だけ milieu.observe() に通し直して
state/milieu.json と ledger/milieu_shadow.tsv を再構築する。
何度実行しても同じ入力からは同じ出力になる（冪等）。

偏差への写像（仮値、ベースライン期間中は変更しない）:
- stir（Quarantine, fatigue免除）: deviation=delta/(delta+threshold),
  residual_tag=delta/(delta+threshold)
  （旧写像 min(1, score/threshold) は score が閾値を桁違いに超えて
  常時1.0に飽和し観測が機能しなかったため、2026-12-21 本人判断で
  偏差写像を直してベースラインを再スタート。旧台帳は
  ledger/milieu_shadow_v0_saturated.tsv に保存）
- flag（Core, hard safety）: wake時のみ deviation=1.0, residual_tag=0
- world（Quarantine, fatigue免除）: wake時のみ
  deviation=min(1, inside_fraction/0.35), residual_tag=0

未測定として残すもの:
- fatigue: 空振り判定が発火記録に載るまで record_wakeup を呼ばない。
  よって beta の効果はこのベースラインでは未測定。
- 保留キューの延命/TTL更新: milieu.py に失効機構が無いため、
  延命理由の分類（有効発火/背景ジッター/独立信号/再結合参照）は未測定。
  保持トリガーの source_group 別件数だけを出す。
"""
import json
import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import milieu  # noqa: E402

JST = timezone(timedelta(hours=9))
SHADOW_START = datetime(2026, 12, 21, 1, 41, 25, tzinfo=JST).timestamp()  # ベースライン再スタート（本人判断 2026-12-21）
HOOK_LOGS = os.path.expanduser("~/hooks/logs")
CELL_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(CELL_DIR, "state", "milieu.json")
LEDGER_PATH = os.path.join(CELL_DIR, "ledger", "milieu_shadow.tsv")
QUEUE_CAP = 100  # milieu.observe() の residual_queue 上限と一致させる


def read_events():
    events = []
    specs = [
        ("awai-stir-sensor.jsonl", "stir", "Quarantine", "stir", True),
        ("awai-flag.jsonl", "flag", "Core", "signal", False),
        ("awai-world-pulse.jsonl", "world-pulse", "Quarantine", "world", True),
    ]
    for fname, cell, layer, source, exempt in specs:
        path = os.path.join(HOOK_LOGS, fname)
        try:
            lines = open(path, encoding="utf-8")
        except OSError:
            continue
        for line in lines:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts = rec.get("started_at_ms", 0) / 1000.0
            if ts < SHADOW_START:
                continue
            payload = rec.get("payload") or {}
            current = rec.get("outcome")
            if cell == "stir":
                thr = payload.get("threshold") or 12.0
                delta = payload.get("delta") or 0.0
                deviation = delta / (delta + thr) if delta > 0 else 0.0
                residual = deviation
                hard = False
            elif cell == "flag":
                if current != "wake":
                    continue
                deviation, residual, hard = 1.0, 0.0, True
            else:  # world-pulse
                if current != "wake":
                    continue
                deviation = min(1.0, (payload.get("inside_fraction") or 0.0) / 0.35)
                residual, hard = 0.0, False
            events.append({
                "ts": ts, "cell": cell, "layer": layer, "source": source,
                "exempt": exempt, "current": current,
                "deviation": round(deviation, 4),
                "residual_tag": round(residual, 4), "hard": hard,
            })
    events.sort(key=lambda e: e["ts"])
    return events


def main():
    state = milieu.default_state(now=SHADOW_START)
    rows = []
    retained_by_source = {}
    for ev in read_events():
        out = milieu.observe(
            state, ev["cell"], ev["source"], ev["deviation"], now=ev["ts"],
            is_hard_safety=ev["hard"], residual_tag=ev["residual_tag"],
            quarantine_exempt=ev["exempt"])
        if out["residual_retained"]:
            retained_by_source[ev["source"]] = \
                retained_by_source.get(ev["source"], 0) + 1
        rows.append([
            datetime.fromtimestamp(ev["ts"], JST).isoformat(timespec="seconds"),
            ev["cell"], ev["layer"], ev["source"], ev["current"],
            str(out["would_fire"]).lower(), ev["deviation"], out["theta"],
            ev["residual_tag"], str(out["residual_retained"]).lower(),
            len(state["residual_queue"]), QUEUE_CAP,
            "hard_safety" if ev["hard"] else "",
        ])
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.makedirs(os.path.dirname(LEDGER_PATH), exist_ok=True)
    header = ["ts_jst", "cell", "layer", "source_group", "current",
              "would_fire", "deviation", "theta", "residual_tag",
              "residual_retained", "queue_len", "queue_cap", "note"]
    with open(LEDGER_PATH, "w", encoding="utf-8") as f:
        f.write("\t".join(header) + "\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")

    now = rows and datetime.fromisoformat(rows[-1][0]).timestamp() or SHADOW_START
    queue = state["residual_queue"]
    ages = [now - q["at"] for q in queue]
    diff_by_layer = {}
    for r in rows:
        if (r[4] == "wake") != (r[5] == "true"):
            diff_by_layer[r[2]] = diff_by_layer.get(r[2], 0) + 1
    summary = {
        "shadow_start_jst": datetime.fromtimestamp(SHADOW_START, JST).isoformat(),
        "rows": len(rows),
        "state_path": STATE_PATH,
        "ledger_path": LEDGER_PATH,
        "queue_len": len(queue),
        "queue_cap": QUEUE_CAP,
        "queue_occupancy": len(queue) / QUEUE_CAP,
        "queue_full_rows": sum(1 for r in rows if r[10] >= QUEUE_CAP),
        "retained_by_source": retained_by_source,
        "retention_reason_classification": "未測定（失効・延命機構がmilieu.pyに無い）",
        "unrewarded_residuals": len(queue),
        "residual_age_sec_max": max(ages) if ages else None,
        "residual_age_sec_mean": (sum(ages) / len(ages)) if ages else None,
        "diff_current_vs_would_fire_by_layer": diff_by_layer,
        "fatigue": state["fatigue"],
        "fatigue_note": "未測定（空振り判定が載るまでrecord_wakeup未投入）",
        "arousal": round(state["arousal"], 4),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
