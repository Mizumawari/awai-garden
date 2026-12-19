#!/usr/bin/env python3
"""実験2: 共有の設計比較（合成・決定的、同一入力再生）。

設計と封をした予想: journal/2026-12-19-sharing-design-experiment.md
"""
import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from population_experiment import (  # noqa: E402
    DIMS, POP, T, burst_at, make_stream, random_detector,
)

ARMS = ["none", "strong", "weak", "archive", "niche", "delayed"]


def signature(det):
    return tuple(i for i, x in enumerate(det.w) if x > 0.3)


def copy_pattern(dst, src_w, src_theta, rng):
    w = list(src_w)
    if rng.random() < 0.5:
        w[rng.randrange(DIMS)] = rng.uniform(0.0, 1.0)
    dst.w = w
    dst.theta = max(1.2, src_theta + rng.uniform(-0.2, 0.2))
    dst.s = 0.0


def run(events, bursts, arm, seed, vote_k):
    rng = random.Random(seed * 104729 + ARMS.index(arm) * 131 + vote_k)
    bursts_by_start = dict(bursts)
    pop = [random_detector(rng) for _ in range(POP)]
    detected = {}
    false_fires = 0
    history = []      # (t, agent, hit)
    archive = []      # (w, theta)

    def scores(lo, hi):
        sc = [0] * len(pop)
        for t, i, hit in history:
            if lo < t <= hi:
                sc[i] += 2 if hit else -1
        return sc

    def share(t):
        if arm == "none":
            return
        if arm == "weak":
            if t % 1000 != 0:
                return
            sc = scores(t - 1000, t)
            order = sorted(range(len(pop)), key=lambda i: sc[i])
            top, bottom = order[-len(pop) // 10:], order[:len(pop) // 10]
            for i in bottom:
                src = pop[rng.choice(top)]
                copy_pattern(pop[i], src.w, src.theta, rng)
            return
        if t % 200 != 0:
            return
        if arm == "delayed":
            sc = scores(t - 400, t - 200)
        else:
            sc = scores(t - 200, t)
        order = sorted(range(len(pop)), key=lambda i: sc[i])
        top, bottom = order[-len(pop) // 10:], order[:len(pop) // 2]
        if arm == "niche":
            niches = {}
            for i in range(len(pop)):
                niches.setdefault(signature(pop[i])[:2], []).append(i)
            for members in niches.values():
                if len(members) < 4:
                    continue
                ranked = sorted(members, key=lambda i: sc[i])
                src = pop[ranked[-1]]
                for i in ranked[:len(ranked) // 2]:
                    copy_pattern(pop[i], src.w, src.theta, rng)
            return
        if arm == "archive":
            for i in top:
                archive.append((list(pop[i].w), pop[i].theta))
            if len(archive) > 200:
                del archive[:len(archive) - 200]
        for n, i in enumerate(bottom):
            if arm == "archive" and archive and n % 3 == 0:
                w, theta = rng.choice(archive)
                copy_pattern(pop[i], w, theta, rng)
            else:
                src = pop[rng.choice(top)]
                copy_pattern(pop[i], src.w, src.theta, rng)

    for t, active in enumerate(events):
        voters = [i for i, det in enumerate(pop) if det.step(active)]
        if len(voters) >= vote_k:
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
        if t > 0:
            share(t)

    def rate(lo, hi, kinds):
        bs = [(s, k) for s, k in bursts if lo <= s < hi and k in kinds]
        if not bs:
            return None
        return sum(1 for s, _ in bs if s in detected) / len(bs)

    successful = [d for d in pop if d.hits > d.false_fires and d.hits >= 3]
    return {
        "A": rate(0, 1200, {"A"}),
        "B2": rate(1200, 2400, {"B"}),
        "B3": rate(2400, T, {"B"}),
        "C": rate(2400, T, {"C"}),
        "false_per_1000": false_fires / T * 1000,
        "distinct_patterns": len({signature(d) for d in successful}),
    }


def main():
    out = {}
    for vote_k in (12, 20):
        out[f"vote_k={vote_k}"] = {}
        for arm in ARMS:
            runs = []
            for seed in range(20):
                events, bursts = make_stream(seed)
                runs.append(run(events, bursts, arm, seed, vote_k))
            out[f"vote_k={vote_k}"][arm] = {
                key: round(statistics.mean(
                    [r[key] for r in runs if r[key] is not None]), 3)
                for key in runs[0]
            }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
