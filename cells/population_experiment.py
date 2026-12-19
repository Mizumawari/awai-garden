#!/usr/bin/env python3
"""集団の変異と水平共有の実験（合成・決定的）。

設計と封をした予想: journal/2026-12-19-ai-native-population-design.md
同一のイベント列を全アームに再生し、単一最適／集団・共有なし／
集団・水平共有あり／ランダム基準を比べる。LLMは呼ばない。
"""
import json
import random
import statistics

DIMS = 12
T = 3000
PATTERNS = {"A": (0, 1, 2), "B": (4, 5, 6), "C": (8, 9, 10)}
POP = 200
VOTE_K = 6          # システム発火に必要な同時発火個体数
SHARE_EVERY = 200
COOLDOWN = 5


def make_stream(seed):
    """イベント列と正解バースト（開始ステップ, 種類）を返す。"""
    rng = random.Random(seed)
    events = []   # 各ステップの活性次元リスト
    bursts = []   # (start, kind)
    t = 0
    while t < T:
        if t < 1200:
            kind, p = "A", 0.012
        elif t < 2400:
            kind, p = "B", 0.012
        else:
            kind, p = ("C" if rng.random() < 0.35 else "B"), 0.012
        if rng.random() < p and t + 4 < T:
            bursts.append((t, kind))
            for dt in range(4):
                events.append(list(PATTERNS[kind]))
            t += 4
            continue
        # ノイズ: ランダムな1-2次元
        events.append(rng.sample(range(DIMS), rng.choice((1, 1, 2))))
        t += 1
    return events[:T], bursts


class Detector:
    __slots__ = ("w", "theta", "decay", "s", "cool", "hits", "false_fires")

    def __init__(self, w, theta, decay):
        self.w = w
        self.theta = theta
        self.decay = decay
        self.s = 0.0
        self.cool = 0
        self.hits = 0
        self.false_fires = 0

    def step(self, active):
        self.s *= self.decay
        for d in active:
            self.s += self.w[d]
        if self.cool > 0:
            self.cool -= 1
            return False
        if self.s >= self.theta:
            self.s = 0.0
            self.cool = COOLDOWN
            return True
        return False


def random_detector(rng):
    w = [0.0] * DIMS
    for d in rng.sample(range(DIMS), rng.choice((2, 3, 3, 4))):
        w[d] = rng.uniform(0.5, 1.0)
    return Detector(w, rng.uniform(1.6, 2.6), rng.uniform(0.5, 0.85))


def burst_at(bursts_by_start, t):
    """t がバースト窓（開始から+6）内なら種類を返す。"""
    for start in range(t - 6, t + 1):
        if start in bursts_by_start:
            return bursts_by_start[start]
    return None


def run_arm(events, bursts, arm, seed):
    arm_offset = {"single": 1, "population": 2, "share": 3, "random": 4}[arm]
    rng = random.Random(seed * 7919 + arm_offset)
    bursts_by_start = dict(bursts)
    if arm == "single":
        w = [0.0] * DIMS
        for d in PATTERNS["A"]:
            w[d] = 1.0
        pop = [Detector(w, 2.0, 0.7)]
        vote_k = 1
    elif arm == "random":
        pop = []
        vote_k = 1
    else:
        pop = [random_detector(rng) for _ in range(POP)]
        vote_k = VOTE_K

    detected = {}          # burst start -> latency
    false_fires = 0
    recent = []            # (t, agent_index, was_hit) 共有の成績用
    for t, active in enumerate(events):
        if arm == "random":
            fired = rng.random() < 0.01
            voters = []
        else:
            voters = [i for i, det in enumerate(pop) if det.step(active)]
            fired = len(voters) >= vote_k
        kind = burst_at(bursts_by_start, t)
        if fired:
            if kind is not None:
                start = max(s for s in bursts_by_start if s <= t <= s + 6)
                if start not in detected:
                    detected[start] = t - start
                for i in voters:
                    pop[i].hits += 1
                    recent.append((t, i, True))
            else:
                false_fires += 1
                for i in voters:
                    pop[i].false_fires += 1
                    recent.append((t, i, False))
        if arm == "share" and t > 0 and t % SHARE_EVERY == 0:
            window = [r for r in recent if r[0] > t - SHARE_EVERY]
            score = [0] * len(pop)
            for _, i, hit in window:
                score[i] += 2 if hit else -1
            order = sorted(range(len(pop)), key=lambda i: score[i])
            top = order[-max(1, len(pop) // 10):]
            bottom = order[:len(pop) // 2]
            for i in bottom:
                src = pop[rng.choice(top)]
                w = list(src.w)
                # 変異: ランダムな次元を1つ入れ替える
                if rng.random() < 0.5:
                    w[rng.randrange(DIMS)] = rng.uniform(0.0, 1.0)
                pop[i].w = w
                pop[i].theta = max(1.2, src.theta + rng.uniform(-0.2, 0.2))
                pop[i].s = 0.0
            recent = []

    def regime_stats(lo, hi, kinds):
        bs = [(s, k) for s, k in bursts if lo <= s < hi and k in kinds]
        if not bs:
            return {"n": 0, "detection_rate": None, "mean_latency": None}
        det = [detected[s] for s, _ in bs if s in detected]
        return {
            "n": len(bs),
            "detection_rate": round(len(det) / len(bs), 3),
            "mean_latency": round(statistics.mean(det), 2) if det else None,
        }

    diversity = None
    if pop:
        successful = [d for d in pop if d.hits > d.false_fires and d.hits >= 3]
        signatures = {tuple(i for i, x in enumerate(d.w) if x > 0.3)
                      for d in successful}
        diversity = {"successful_agents": len(successful),
                     "distinct_patterns": len(signatures)}
    return {
        "regime1_A": regime_stats(0, 1200, {"A"}),
        "regime2_B": regime_stats(1200, 2400, {"B"}),
        "regime3_B": regime_stats(2400, T, {"B"}),
        "regime3_C_novel": regime_stats(2400, T, {"C"}),
        "false_fires_per_1000": round(false_fires / T * 1000, 2),
        "diversity": diversity,
        "detector_evaluations": len(pop) * T,
    }


def main():
    arms = ["single", "population", "share", "random"]
    seeds = list(range(20))
    per_arm = {a: [] for a in arms}
    for seed in seeds:
        events, bursts = make_stream(seed)
        for arm in arms:
            per_arm[arm].append(run_arm(events, bursts, arm, seed))

    summary = {}
    for arm, runs in per_arm.items():
        def avg(path):
            vals = []
            for r in runs:
                v = r
                for key in path:
                    v = v[key] if isinstance(v, dict) else None
                if v is not None:
                    vals.append(v)
            return round(statistics.mean(vals), 3) if vals else None
        summary[arm] = {
            "regime1_A_detection": avg(["regime1_A", "detection_rate"]),
            "regime2_B_detection": avg(["regime2_B", "detection_rate"]),
            "regime3_B_detection": avg(["regime3_B", "detection_rate"]),
            "regime3_C_novel_detection": avg(["regime3_C_novel", "detection_rate"]),
            "false_fires_per_1000": avg(["false_fires_per_1000"]),
            "distinct_successful_patterns": avg(["diversity", "distinct_patterns"]),
            "detector_evaluations": runs[0]["detector_evaluations"],
        }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
