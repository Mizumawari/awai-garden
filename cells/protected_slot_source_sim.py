#!/usr/bin/env python3
"""自己改善ループ3周目 候補①: 弱い順＋出典上限の安い合成確認。

事前登録: preregistration.md（実行前固定）。シャドウ本番には入れない。
背景stream・tag減衰・種/ノイズ条件は2周目 protected_slot_selection_sim.py と同一。
追加は出典（source_group）ラベルと、出典上限つき弱い順の選別のみ。

方式:
- none: 保護枠なし（tag減衰単独の対照）
- weakest: 2周目の弱い順（出典上限なし、土台一致確認用）
- weakest_src_cap2: 同一出典最大2件の制約下でtagの小さい順に最大5件

シナリオ:
- A: 種tag=0.32を7日目、参照21日目（2周目Aと同一）
- B_main: 弱いノイズtag=0.31×5件（全て同一出典noise_src）＋種（seed_src）
- B_same: ノイズ5件と種が同一出典seed_src
- B_distinct: ノイズ5件が互いに異なる出典、種はseed_src
背景の出典は到着順にbg0〜bg3を循環割当。
"""
import math

DAYS = 30
STIR_EVERY_H = 6
TAG_FLOOR = 0.3
TAU_H = 7 * 24
CAPACITY = 5
SRC_CAP = 2


def background_stream():
    """2周目と同一。出典は到着順にbg0〜bg3を循環。"""
    events = []
    h = 0.0
    i = 0
    bg_idx = 0
    while h < DAYS * 24:
        tag = 0.35 + 0.3 * abs(math.sin(i * 1.7))
        if tag > TAG_FLOOR:
            events.append((h, round(tag, 3), "bg", f"bg{bg_idx % 4}"))
            bg_idx += 1
        h += STIR_EVERY_H
        i += 1
    return events


def scenario_events(name):
    """(hour, tag, kind, source_group) のリスト。"""
    events = list(background_stream())
    if name == "A":
        events.append((7 * 24.0, 0.32, "seed", "seed_src"))
    elif name in ("B_main", "B_same", "B_distinct"):
        for k, h in enumerate((0, 24, 48, 72, 96)):
            if name == "B_main":
                src = "noise_src"
            elif name == "B_same":
                src = "seed_src"
            else:
                src = f"noise_src{k}"
            events.append((float(h), 0.31, "noise", src))
        events.append((7 * 24.0, 0.32, "seed", "seed_src"))
    else:
        raise ValueError(name)
    events.sort(key=lambda e: e[0])
    return events


class Protected:
    """容量5の保護枠。失効のたびに制約下の弱い順で選び直す。"""

    def __init__(self, method):
        self.method = method
        self.items = []  # dict: born, tag, kind, id, source

    def offer(self, item):
        if self.method == "none":
            return
        cap = SRC_CAP if self.method == "weakest_src_cap2" else None
        pool = sorted(self.items + [item], key=lambda q: (q["tag"], q["id"]))
        chosen = []
        per_src = {}
        for q in pool:
            if len(chosen) >= CAPACITY:
                break
            if cap is not None and per_src.get(q["source"], 0) >= cap:
                continue
            chosen.append(q)
            per_src[q["source"]] = per_src.get(q["source"], 0) + 1
        self.items = chosen


def run(scenario, method):
    events = scenario_events(scenario)
    refs = [21 * 24.0]
    protected = Protected(method)
    queue = []
    next_id = 0
    seed_id = None
    seed_alive_at_ref = None
    expired_total = 0

    timeline = sorted(set([h for h, _, _, _ in events] + refs))
    events_by_hour = {}
    for h, tag, kind, src in events:
        events_by_hour.setdefault(h, []).append((tag, kind, src))

    for hour in timeline:
        if hour in refs:
            seed_alive_at_ref = (
                any(q["id"] == seed_id for q in queue)
                or any(q["id"] == seed_id for q in protected.items))
        for tag, kind, src in events_by_hour.get(hour, []):
            item = {"id": next_id, "born": hour, "tag": tag,
                    "kind": kind, "source": src}
            next_id += 1
            if kind == "seed":
                seed_id = item["id"]
            queue.append(item)
        keep = []
        for q in queue:
            age = hour - q["born"]
            if q["tag"] * math.exp(-age / TAU_H) > TAG_FLOOR:
                keep.append(q)
            else:
                expired_total += 1
                protected.offer(dict(q, expired_at=hour))
        queue = keep

    return {
        "scenario": scenario,
        "method": method,
        "seed_alive_at_ref": seed_alive_at_ref,
        "final_queue": len(queue),
        "final_protected": len(protected.items),
        "final_total": len(queue) + len(protected.items),
        "expired_total": expired_total,
        "protected": sorted(
            (q["kind"], q["tag"], q["source"]) for q in protected.items),
    }


def main():
    for scenario in ("A", "B_main", "B_same", "B_distinct"):
        for method in ("none", "weakest", "weakest_src_cap2"):
            r = run(scenario, method)
            print(f"[{scenario}] {method}: "
                  f"seed_alive_at_ref={r['seed_alive_at_ref']} "
                  f"final_total={r['final_total']} "
                  f"(queue={r['final_queue']}+protected={r['final_protected']}) "
                  f"expired_total={r['expired_total']} "
                  f"protected={r['protected']}")


if __name__ == "__main__":
    main()
