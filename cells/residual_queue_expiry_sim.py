#!/usr/bin/env python3
"""残響キュー失効規則の合成検証（設計用、シャドウ本番には入れない）。

入力はシャドウ台帳の実測に寄せた合成ストリーム:
- stir由来の残響が約6時間ごとに1件、residual_tagは0.3〜0.7
- flag wake（hard safety）が不定期、残響は保持しない
- 30日分を決定的に生成し、失効規則ごとに
  キュー長・最古滞留・未報酬残響の生存を比べる。
"""
import math

DAYS = 30
STIR_EVERY_H = 6
TAG_FLOOR = 0.3


def stream():
    events = []  # (hour, tag)
    h = 0.0
    i = 0
    while h < DAYS * 24:
        tag = 0.35 + 0.3 * abs(math.sin(i * 1.7))  # 決定的なばらつき
        if tag > TAG_FLOOR:
            events.append((h, round(tag, 3)))
        h += STIR_EVERY_H
        i += 1
    return events


def run(rule):
    queue = []  # [born_hour, tag, last_ref_hour]
    max_len = 0
    expired = 0
    for hour, tag in stream():
        # 再結合参照: 新しい残響と tag が近い既存残響は参照されたとみなす
        for q in queue:
            if abs(q[1] - tag) < 0.05:
                q[2] = hour
        queue.append([hour, tag, hour])
        keep = []
        for q in queue:
            age = hour - q[0]
            if rule == "none":
                keep.append(q)
            elif rule == "ttl_7d":
                (keep if age <= 7 * 24 else []).append(q) if age <= 7 * 24 else None
                if age > 7 * 24:
                    expired += 1
            elif rule == "decay":
                # tag が減衰して floor を割ったら失効（tau=7日）
                if q[1] * math.exp(-age / (7 * 24)) > TAG_FLOOR:
                    keep.append(q)
                else:
                    expired += 1
            elif rule == "ref_only":
                # 再結合参照が14日なければ失効。参照で延命
                if hour - q[2] <= 14 * 24:
                    keep.append(q)
                else:
                    expired += 1
        queue = keep
        max_len = max(max_len, len(queue))
    end = DAYS * 24
    oldest = max((end - q[0] for q in queue), default=0)
    return {"rule": rule, "final_len": len(queue), "max_len": max_len,
            "expired": expired, "oldest_age_days": round(oldest / 24, 1)}


if __name__ == "__main__":
    for rule in ["none", "ttl_7d", "decay", "ref_only"]:
        print(run(rule))
