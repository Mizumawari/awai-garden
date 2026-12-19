#!/usr/bin/env python3
"""実験4: 相関を断つ仕組み。

設計と封をした予想: journal/2026-12-19-decorrelation-experiment-design.md
初期集団を共通事前分布＋小さな摂動で相関させ、情報ボトルネック・
意図的な忘却・表現形式の分割が振る舞いの距離と未知検出を変えるか測る。
再結合信号Dは両半分が揃わないと投票閾値に届きにくい強さにする。
全アーム検出器200個体、同一入力再生、総評価回数同一。LLMは呼ばない。
"""
import itertools
import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from population_experiment import DIMS, POP, T, Detector, burst_at  # noqa: E402

PATTERNS = {"A": (0, 1, 2), "B": (4, 5, 6), "C": (8, 9, 10), "D": (0, 1, 4, 5)}
ARMS = ["control", "bottleneck", "forgetting", "representation", "combined"]
VOTE_K = 20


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


def correlated_detector(rng):
    """共通事前分布（A寄り）＋小さな摂動。実効多様性が低い初期集団。"""
    w = [rng.uniform(0.0, 0.15) for _ in range(DIMS)]
    for d in PATTERNS["A"]:
        w[d] = rng.uniform(0.8, 1.0)
    return Detector(w, rng.uniform(2.0, 2.4), rng.uniform(0.6, 0.8))


def behavior_signature(det, mask=None, perm=None):
    sig = []
    for kind in ("A", "B", "C", "D"):
        dims = PATTERNS[kind]
        if perm is not None:
            dims = tuple(perm[d] for d in dims)
        if mask is not None:
            dims = tuple(d for d in dims if d in mask)
        s, fired = 0.0, False
        for _ in range(4):
            s *= det.decay
            s += sum(det.w[d] for d in dims)
            if s >= det.theta:
                fired = True
                break
        sig.append("1" if fired else "0")
    return "".join(sig)


def run(events, bursts, arm, seed):
    rng = random.Random(seed * 15485863 + ARMS.index(arm) * 977)
    bursts_by_start = dict(bursts)
    pop = [correlated_detector(rng) for _ in range(POP)]
    masks = [None] * POP
    perms = [None] * POP
    if arm in ("bottleneck", "combined"):
        masks = [set(rng.sample(range(DIMS), 6)) for _ in range(POP)]
    if arm in ("representation", "combined"):
        group_perms = []
        for _ in range(4):
            p = list(range(DIMS))
            rng.shuffle(p)
            group_perms.append(p)
        perms = [group_perms[i % 4] for i in range(POP)]
    detected, false_fires = {}, 0
    for t, active in enumerate(events):
        voters = []
        for i, det in enumerate(pop):
            dims = active
            if perms[i] is not None:
                dims = [perms[i][d] for d in dims]
            if masks[i] is not None:
                dims = [d for d in dims if d in masks[i]]
            if det.step(dims):
                voters.append(i)
        if len(voters) >= VOTE_K:
            kind = burst_at(bursts_by_start, t)
            if kind is not None:
                start = max(s for s in bursts_by_start if s <= t <= s + 6)
                detected.setdefault(start, t - start)
                for i in voters:
                    pop[i].hits += 1
            else:
                false_fires += 1
                for i in voters:
                    pop[i].false_fires += 1
        if arm in ("forgetting", "combined") and t > 0 and t % 500 == 0:
            for i in rng.sample(range(POP), POP // 4):
                pop[i] = correlated_detector(rng)

    def rate(lo, hi, kinds):
        bs = [(s, k) for s, k in bursts if lo <= s < hi and k in kinds]
        return (sum(1 for s, _ in bs if s in detected) / len(bs)) if bs else None

    sigs = [behavior_signature(pop[i], masks[i], perms[i]) for i in range(POP)]
    pair_dist = statistics.mean(
        sum(a != b for a, b in zip(s1, s2))
        for s1, s2 in itertools.combinations(sigs, 2)
    )
    return {
        "A": rate(0, 1200, {"A"}),
        "B": rate(1200, 2400, {"B"}),
        "D_recombination": rate(2400, T, {"D"}),
        "C_novel": rate(2400, T, {"C"}),
        "false_per_1000": false_fires / T * 1000,
        "signature_kinds": len(set(sigs)),
        "pairwise_distance": pair_dist,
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
