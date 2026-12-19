#!/usr/bin/env python3
"""実験3: 総計算量同一・再結合タスク・行動多様性アーカイブ。

設計と封をした予想: journal/2026-12-19-external-review-and-experiment3.md
全アーム検出器200個体で総評価回数を揃える。
"""
import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from population_experiment import DIMS, POP, T, Detector, burst_at, random_detector  # noqa: E402

PATTERNS = {"A": (0, 1, 2), "B": (4, 5, 6), "C": (8, 9, 10), "D": (0, 1, 4, 5)}
ARMS = ["single200", "none", "niche_winner_archive", "proposal"]
VOTE_K = 12
CORE_N = 150


def make_stream(seed):
    rng = random.Random(seed)
    events, bursts = [], []
    t = 0
    while t < T:
        if t < 1200:
            kind = "A"
        elif t < 2400:
            kind = "B"
        else:
            kind = rng.choice(("D", "D", "C"))
        if rng.random() < 0.012 and t + 4 < T:
            bursts.append((t, kind))
            for _ in range(4):
                events.append(list(PATTERNS[kind]))
            t += 4
            continue
        events.append(rng.sample(range(DIMS), rng.choice((1, 1, 2))))
        t += 1
    return events[:T], bursts


def behavior_signature(det):
    """探針パターンA/B/C/Dのどれに発火するかで振る舞いを表す。"""
    sig = []
    for kind in ("A", "B", "C", "D"):
        s = 0.0
        fired = False
        for _ in range(4):
            s *= det.decay
            s += sum(det.w[d] for d in PATTERNS[kind])
            if s >= det.theta:
                fired = True
                break
        sig.append("1" if fired else "0")
    return "".join(sig)


def copy_pattern(dst, src_w, src_theta, rng):
    w = list(src_w)
    if rng.random() < 0.5:
        w[rng.randrange(DIMS)] = rng.uniform(0.0, 1.0)
    dst.w = w
    dst.theta = max(1.2, src_theta + rng.uniform(-0.2, 0.2))
    dst.s = 0.0


def run(events, bursts, arm, seed):
    rng = random.Random(seed * 15485863 + ARMS.index(arm) * 977)
    bursts_by_start = dict(bursts)
    if arm == "single200":
        w = [0.0] * DIMS
        for d in PATTERNS["A"]:
            w[d] = 1.0
        pop = [Detector(list(w), 2.0, 0.7) for _ in range(POP)]
    else:
        pop = [random_detector(rng) for _ in range(POP)]
    detected, false_fires, history = {}, 0, []
    winner_archive, behavior_archive = [], {}

    def scores(lo, hi, indices):
        sc = {i: 0 for i in indices}
        for t, i, hit in history:
            if lo < t <= hi and i in sc:
                sc[i] += 2 if hit else -1
        return sc

    def niche_share(t, indices):
        sc = scores(t - 200, t, indices)
        niches = {}
        for i in indices:
            key = tuple(j for j, x in enumerate(pop[i].w) if x > 0.3)[:2]
            niches.setdefault(key, []).append(i)
        for members in niches.values():
            if len(members) < 4:
                continue
            ranked = sorted(members, key=lambda i: sc[i])
            src = pop[ranked[-1]]
            for i in ranked[:len(ranked) // 2]:
                copy_pattern(pop[i], src.w, src.theta, rng)

    for t, active in enumerate(events):
        voters = [i for i, det in enumerate(pop) if det.step(active)]
        if len(voters) >= VOTE_K:
            kind = burst_at(bursts_by_start, t)
            if kind is not None:
                start = max(s for s in bursts_by_start if s <= t <= s + 6)
                detected.setdefault(start, t - start)
                for i in voters:
                    pop[i].hits += 1
                    history.append((t, i, True))
            else:
                false_fires += 1
                for i in voters:
                    pop[i].false_fires += 1
                    history.append((t, i, False))
        if t == 0 or t % 200 != 0:
            continue
        if arm == "niche_winner_archive":
            niche_share(t, list(range(POP)))
            sc = scores(t - 200, t, list(range(POP)))
            top = sorted(range(POP), key=lambda i: sc[i])[-POP // 10:]
            for i in top:
                winner_archive.append((list(pop[i].w), pop[i].theta))
            bottom = sorted(range(POP), key=lambda i: sc[i])[:POP // 10]
            for i in bottom:
                if winner_archive:
                    w, theta = rng.choice(winner_archive[-200:])
                    copy_pattern(pop[i], w, theta, rng)
        elif arm == "proposal":
            core = list(range(CORE_N))
            quarantine = list(range(CORE_N, POP))
            niche_share(t, core)
            # 行動多様性アーカイブ: 振る舞い署名ごとに1つ保持
            for i in range(POP):
                sig = behavior_signature(pop[i])
                if sig not in behavior_archive or rng.random() < 0.1:
                    behavior_archive[sig] = (list(pop[i].w), pop[i].theta)
            # 検疫層の下位へアーカイブから再導入（勝率ではなく多様性）
            sc_q = scores(t - 200, t, quarantine)
            worst_q = sorted(quarantine, key=lambda i: sc_q[i])[:10]
            for i in worst_q:
                w, theta = rng.choice(list(behavior_archive.values()))
                copy_pattern(pop[i], w, theta, rng)
            # 遅延昇格: 直近で当たった検疫個体をCore下位へ
            sc_c = scores(t - 200, t, core)
            worst_c = sorted(core, key=lambda i: sc_c[i])[:5]
            promoted = [i for i in quarantine if sc_q[i] >= 4]
            for i in worst_c:
                if promoted:
                    src = pop[rng.choice(promoted)]
                    copy_pattern(pop[i], src.w, src.theta, rng)

    def rate(lo, hi, kinds):
        bs = [(s, k) for s, k in bursts if lo <= s < hi and k in kinds]
        return (sum(1 for s, _ in bs if s in detected) / len(bs)) if bs else None

    successful = [d for d in pop if d.hits > d.false_fires and d.hits >= 3]
    return {
        "A": rate(0, 1200, {"A"}),
        "B": rate(1200, 2400, {"B"}),
        "D_recombination": rate(2400, T, {"D"}),
        "C_novel": rate(2400, T, {"C"}),
        "false_per_1000": false_fires / T * 1000,
        "behavior_diversity": len({behavior_signature(d) for d in successful}),
        "detector_evaluations": POP * T,
    }


def main():
    out = {}
    for arm in ARMS:
        runs = []
        for seed in range(20):
            events, bursts = make_stream(seed)
            runs.append(run(events, bursts, arm, seed))
        out[arm] = {
            key: round(statistics.mean([r[key] for r in runs if r[key] is not None]), 3)
            for key in runs[0]
        }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
