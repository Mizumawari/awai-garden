#!/usr/bin/env python3
"""自己改善ループ2周目 候補①: 保護枠の選別方式の安い合成確認。

事前登録: preregistration.md（実行前固定）。シャドウ本番には入れない。
背景streamとtag減衰は cells/residual_queue_expiry_sim.py と同一条件。
保護枠（容量5）の選別方式 first_come / weakest / latest / random を、
種の到着順位をずらしたシナリオA/B/Cで比較する。
"""
import math
import random

DAYS = 30
STIR_EVERY_H = 6
TAG_FLOOR = 0.3
TAU_H = 7 * 24
CAPACITY = 5


def background_stream():
    """residual_queue_expiry_sim.py の stream() と同一。"""
    events = []
    h = 0.0
    i = 0
    while h < DAYS * 24:
        tag = 0.35 + 0.3 * abs(math.sin(i * 1.7))
        if tag > TAG_FLOOR:
            events.append((h, round(tag, 3)))
        h += STIR_EVERY_H
        i += 1
    return events


def scenario_events(name):
    """(hour, tag, kind) のリスト。kind: bg / seed / noise。"""
    events = [(h, tag, "bg") for h, tag in background_stream()]
    if name == "A":
        events.append((7 * 24.0, 0.32, "seed"))
    elif name == "B":
        for h in (0, 24, 48, 72, 96):
            events.append((float(h), 0.31, "noise"))
        events.append((7 * 24.0, 0.32, "seed"))
    elif name == "C":
        for d in (7, 9, 11, 13, 15):
            events.append((d * 24.0, 0.32, "seed"))
    else:
        raise ValueError(name)
    events.sort(key=lambda e: e[0])
    return events


def seed_references(name):
    """種の参照時刻リスト（到着順）。"""
    if name in ("A", "B"):
        return [21 * 24.0]
    return [(d + 14) * 24.0 for d in (7, 9, 11, 13, 15)]


class Protected:
    """容量5の保護枠。選別方式ごとに失効件の受け入れを決める。"""

    def __init__(self, method, rng=None):
        self.method = method
        self.items = []  # dict: born, tag, kind, id
        self.rng = rng
        self.seen_expired = 0

    def offer(self, item):
        self.seen_expired += 1
        if self.method == "none":
            return
        if len(self.items) < CAPACITY:
            self.items.append(item)
            return
        if self.method == "first_come":
            return
        if self.method == "weakest":
            worst = max(self.items, key=lambda q: q["tag"])
            if item["tag"] < worst["tag"]:
                self.items.remove(worst)
                self.items.append(item)
            return
        if self.method == "latest":
            oldest = min(self.items, key=lambda q: q["expired_at"])
            self.items.remove(oldest)
            self.items.append(item)
            return
        if self.method == "random":
            # reservoir sampling: n件目の失効を確率 CAPACITY/n で入れる
            j = self.rng.randrange(self.seen_expired)
            if j < CAPACITY:
                self.items[j] = item
            return
        raise ValueError(self.method)


def run(scenario, method, rng_seed=None):
    events = scenario_events(scenario)
    refs = seed_references(scenario)
    rng = random.Random(rng_seed) if method == "random" else None
    protected = Protected(method, rng)
    queue = []
    next_id = 0
    seed_ids = []          # 到着順の種id
    seed_alive_at_ref = []  # 参照時刻ごとの生存（到着順に対応）
    ref_idx = 0
    expired_total = 0
    seed_expired_at = []

    # 参照時刻の直前チェックのため、イベント時刻と参照時刻を時系列に処理する
    timeline = sorted(set([h for h, _, _ in events] + refs))
    events_by_hour = {}
    for h, tag, kind in events:
        events_by_hour.setdefault(h, []).append((tag, kind))

    for hour in timeline:
        # 参照チェックは、その時刻の到着・失効処理の直前に行う
        while ref_idx < len(refs) and refs[ref_idx] == hour:
            sid = seed_ids[ref_idx]
            alive = (any(q["id"] == sid for q in queue)
                     or any(q["id"] == sid for q in protected.items))
            seed_alive_at_ref.append(alive)
            ref_idx += 1
        for tag, kind in events_by_hour.get(hour, []):
            item = {"id": next_id, "born": hour, "tag": tag, "kind": kind}
            next_id += 1
            if kind == "seed":
                seed_ids.append(item["id"])
            queue.append(item)
        keep = []
        for q in queue:
            age = hour - q["born"]
            if q["tag"] * math.exp(-age / TAU_H) > TAG_FLOOR:
                keep.append(q)
            else:
                expired_total += 1
                q = dict(q, expired_at=hour)
                if q["kind"] == "seed":
                    seed_expired_at.append(hour)
                protected.offer(q)
        queue = keep

    return {
        "scenario": scenario,
        "method": method,
        "seed_alive_at_ref": seed_alive_at_ref,
        "seed_expired_at_h": seed_expired_at,
        "final_queue": len(queue),
        "final_protected": len(protected.items),
        "final_total": len(queue) + len(protected.items),
        "expired_total": expired_total,
        "protected_kinds": sorted(q["kind"] for q in protected.items),
        "protected_tags": sorted(q["tag"] for q in protected.items),
    }


def main():
    for scenario in ("A", "B", "C"):
        base = run(scenario, "none")
        print(f"[{scenario}] decay-alone final_total={base['final_total']} "
              f"seed_alive_at_ref={base['seed_alive_at_ref']} "
              f"expired_total={base['expired_total']}")
        for method in ("first_come", "weakest", "latest"):
            r = run(scenario, method)
            print(f"[{scenario}] {method}: seed_alive_at_ref={r['seed_alive_at_ref']} "
                  f"final_total={r['final_total']} (queue={r['final_queue']}"
                  f"+protected={r['final_protected']}) "
                  f"protected_kinds={r['protected_kinds']} "
                  f"protected_tags={r['protected_tags']}")
        trials = 200
        alive_counts = []
        for s in range(trials):
            r = run(scenario, "random", rng_seed=s)
            alive_counts.append(sum(r["seed_alive_at_ref"]))
        n_seeds = len(seed_references(scenario))
        if n_seeds == 1:
            print(f"[{scenario}] random: seed survival rate="
                  f"{sum(alive_counts) / trials:.3f} ({sum(alive_counts)}/{trials})")
        else:
            print(f"[{scenario}] random: mean seeds alive at ref="
                  f"{sum(alive_counts) / trials:.3f} / {n_seeds}")


if __name__ == "__main__":
    main()
