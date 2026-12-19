#!/usr/bin/env python3
"""実験5: 部分一致では発火できない再結合信号。

設計と封をした予想: journal/2026-12-20-recombination2-experiment.md

検出器は2次（相互作用型）:
  score = sum_i w_i x_i + sum_{i<j} u_ij x_i x_j
線形重みはL1ノルム=1、相互作用ペアは異なる次元グループ間のみ。
再結合D=(0,1,4,5)振幅0.5では線形項の最大が0.5で、発火水準0.6に
届かない。Dに発火するにはA側×B側をまたぐ相互作用ペアが必須。
発火はスコア0.6以上が2ステップ連続したとき（持続一致）。

全アーム検出器200個体・4800ステップで総評価回数を揃える。
初期集団はシードごとに全アーム共通。同一入力再生。LLMは呼ばない。
"""
import json
import random
import statistics
import sys

DIMS = 12
POP = 200
T = 4800
REGIME = 1600
CORE_N = 150
SCORE_THETA = 0.6
PATTERNS = {
    "A": ((0, 1, 2), 1.0),
    "B": ((4, 5, 6), 1.0),
    "C": ((8, 9, 10), 1.0),
    "D": ((0, 1, 4, 5), 0.5),
    "P1": ((0, 1), 1.0),   # デコイ: A側の部分パターン
    "P2": ((4, 5), 1.0),   # デコイ: B側の部分パターン
}
ARMS = ["none", "strong", "niche", "quarantine_repr"]
VOTE_KS = [16, 12]


def group(d):
    return d // 4


def random_spec(rng):
    """正規座標系での検出器仕様 (w, pairs)。pairsは (i, j, u)。"""
    k = rng.choice((2, 3, 3, 4))
    w = [0.0] * DIMS
    for d in rng.sample(range(DIMS), k):
        w[d] = rng.uniform(0.5, 1.0)
    s = sum(w)
    w = [x / s for x in w]
    pairs = []
    while len(pairs) < 3:
        i, j = rng.sample(range(DIMS), 2)
        if group(i) == group(j):
            continue
        pairs.append((min(i, j), max(i, j), rng.uniform(1.2, 2.0)))
    return (w, pairs)


class Detector2:
    __slots__ = ("w", "pairs", "prev_ok", "cool", "hits", "false_fires")

    def __init__(self, w, pairs):
        self.w = w
        self.pairs = pairs
        self.prev_ok = False
        self.cool = 0
        self.hits = 0
        self.false_fires = 0

    def score(self, active):
        # active: {dim: amplitude}
        s = sum(self.w[d] * a for d, a in active.items())
        for i, j, u in self.pairs:
            if i in active and j in active:
                s += u * active[i] * active[j]
        return s

    def step(self, active):
        ok = self.score(active) >= SCORE_THETA
        fired = ok and self.prev_ok and self.cool == 0
        self.prev_ok = ok
        if self.cool > 0:
            self.cool -= 1
        if fired:
            self.cool = 5
            self.prev_ok = False
        return fired


def spec_to_detector(spec, perm=None):
    """正規仕様を、表現形式permで観測する検出器へ変換する。
    perm[d] = 元の次元dが観測側で現れる次元。"""
    w, pairs = spec
    if perm is None:
        return Detector2(list(w), list(pairs))
    w2 = [0.0] * DIMS
    for d in range(DIMS):
        w2[perm[d]] = w[d]
    pairs2 = [(min(perm[i], perm[j]), max(perm[i], perm[j]), u)
              for i, j, u in pairs]
    return Detector2(w2, pairs2)


def detector_to_spec(det, perm=None):
    if perm is None:
        return (list(det.w), list(det.pairs))
    inv = [0] * DIMS
    for d in range(DIMS):
        inv[perm[d]] = d
    w = [det.w[perm[d]] for d in range(DIMS)]
    pairs = [(min(inv[i], inv[j]), max(inv[i], inv[j]), u)
             for i, j, u in det.pairs]
    return (w, pairs)


def mutate_spec(spec, rng):
    w, pairs = list(spec[0]), list(spec[1])
    if rng.random() < 0.5:
        w[rng.randrange(DIMS)] = rng.uniform(0.0, 0.5)
        s = sum(w)
        if s > 0:
            w = [x / s for x in w]
    if rng.random() < 0.3 and pairs:
        idx = rng.randrange(len(pairs))
        while True:
            i, j = rng.sample(range(DIMS), 2)
            if group(i) != group(j):
                break
        pairs[idx] = (min(i, j), max(i, j), rng.uniform(1.2, 2.0))
    return (w, pairs)


def make_stream(seed):
    rng = random.Random(seed)
    events, bursts = [], []  # events: {dim: amp}, bursts: (start, kind)
    t = 0
    while t < T:
        if t < REGIME:
            kind = "A"
        elif t < 2 * REGIME:
            kind = "B"
        else:
            kind = rng.choice(("D", "D", "C", "P"))
            if kind == "P":
                kind = rng.choice(("P1", "P2"))
        if rng.random() < 0.012 and t + 4 < T:
            bursts.append((t, kind))
            dims, amp = PATTERNS[kind]
            for _ in range(4):
                events.append({d: amp for d in dims})
            t += 4
            continue
        events.append({d: 1.0 for d in
                       rng.sample(range(DIMS), rng.choice((1, 1, 2)))})
        t += 1
    return events[:T], bursts


def behavior_signature(spec):
    """正規仕様が探針A/B/C/Dのどれに発火水準で応答するか。"""
    det = spec_to_detector(spec)
    sig = []
    for kind in ("A", "B", "C", "D"):
        dims, amp = PATTERNS[kind]
        sig.append("1" if det.score({d: amp for d in dims}) >= SCORE_THETA
                   else "0")
    return "".join(sig)


def run(events, bursts, arm, seed, vote_k):
    rng = random.Random(seed * 15485863 + ARMS.index(arm) * 977 + vote_k)
    init_rng = random.Random(seed * 7919 + 5)
    specs = [random_spec(init_rng) for _ in range(POP)]

    perms = [None] * POP
    if arm == "quarantine_repr":
        group_perms = []
        for _ in range(4):
            p = list(range(DIMS))
            rng.shuffle(p)
            group_perms.append(p)
        perms = [None] * CORE_N + [group_perms[i % 4]
                                   for i in range(POP - CORE_N)]
    pop = [spec_to_detector(specs[i], perms[i]) for i in range(POP)]

    bursts_by_start = dict(bursts)
    detected, false_fires, decoy_fires, history = {}, 0, 0, []
    behavior_archive = {}

    def scores(lo, hi, indices):
        sc = {i: 0 for i in indices}
        for t, i, hit in history:
            if lo < t <= hi and i in sc:
                sc[i] += 2 if hit else -1
        return sc

    def copy_into(dst_idx, src_spec):
        new = spec_to_detector(mutate_spec(src_spec, rng), perms[dst_idx])
        pop[dst_idx].w, pop[dst_idx].pairs = new.w, new.pairs
        pop[dst_idx].prev_ok = False

    def niche_share(t, indices):
        sc = scores(t - 200, t, indices)
        niches = {}
        for i in indices:
            spec = detector_to_spec(pop[i], perms[i])
            key = tuple(j for j, x in enumerate(spec[0]) if x > 0.2)[:2]
            niches.setdefault(key, []).append(i)
        for members in niches.values():
            if len(members) < 4:
                continue
            ranked = sorted(members, key=lambda i: sc[i])
            src_spec = detector_to_spec(pop[ranked[-1]], perms[ranked[-1]])
            for i in ranked[:len(ranked) // 2]:
                copy_into(i, src_spec)

    for t, active in enumerate(events):
        voters = []
        for i, det in enumerate(pop):
            obs = active
            if perms[i] is not None:
                obs = {perms[i][d]: a for d, a in active.items()}
            if det.step(obs):
                voters.append(i)
        if len(voters) >= vote_k:
            kind = None
            start = None
            for s in range(t - 6, t + 1):
                if s in bursts_by_start:
                    start, kind = s, bursts_by_start[s]
            if kind in ("A", "B", "C", "D"):
                detected.setdefault(start, t - start)
                for i in voters:
                    pop[i].hits += 1
                    history.append((t, i, True))
            else:
                false_fires += 1
                if kind in ("P1", "P2"):
                    decoy_fires += 1
                for i in voters:
                    pop[i].false_fires += 1
                    history.append((t, i, False))
        if t == 0 or t % 200 != 0 or arm == "none":
            continue
        if arm == "strong":
            sc = scores(t - 200, t, list(range(POP)))
            order = sorted(range(POP), key=lambda i: sc[i])
            top = order[-POP // 10:]
            for i in order[:POP // 2]:
                src = rng.choice(top)
                copy_into(i, detector_to_spec(pop[src], perms[src]))
        elif arm == "niche":
            niche_share(t, list(range(POP)))
        elif arm == "quarantine_repr":
            core = list(range(CORE_N))
            quarantine = list(range(CORE_N, POP))
            niche_share(t, core)
            for i in range(POP):
                spec = detector_to_spec(pop[i], perms[i])
                sig = behavior_signature(spec)
                if sig not in behavior_archive or rng.random() < 0.1:
                    behavior_archive[sig] = spec
            sc_q = scores(t - 200, t, quarantine)
            worst_q = sorted(quarantine, key=lambda i: sc_q[i])[:10]
            for i in worst_q:
                copy_into(i, rng.choice(list(behavior_archive.values())))
            sc_c = scores(t - 200, t, core)
            worst_c = sorted(core, key=lambda i: sc_c[i])[:5]
            promoted = [i for i in quarantine if sc_q[i] >= 4]
            for i in worst_c:
                if promoted:
                    src = rng.choice(promoted)
                    copy_into(i, detector_to_spec(pop[src], perms[src]))

    def rate(lo, hi, kinds):
        bs = [(s, k) for s, k in bursts if lo <= s < hi and k in kinds]
        if not bs:
            return None
        return sum(1 for s, _ in bs if s in detected) / len(bs)

    sigs = [behavior_signature(detector_to_spec(pop[i], perms[i]))
            for i in range(POP)]
    return {
        "A": rate(0, REGIME, {"A"}),
        "B": rate(REGIME, 2 * REGIME, {"B"}),
        "D_recombination": rate(2 * REGIME, T, {"D"}),
        "C_novel": rate(2 * REGIME, T, {"C"}),
        "false_per_1000": false_fires / T * 1000,
        "decoy_fires_per_run": decoy_fires,
        "signature_kinds": len(set(sigs)),
        "detector_evaluations": POP * T,
    }


def main():
    seeds = list(range(30))
    if len(sys.argv) > 1 and sys.argv[1] == "--smoke":
        seeds = [1000]
    out = {}
    for vote_k in VOTE_KS:
        out[f"vote_k={vote_k}"] = {}
        for arm in ARMS:
            runs = []
            for seed in seeds:
                events, bursts = make_stream(seed)
                runs.append(run(events, bursts, arm, seed, vote_k))
            out[f"vote_k={vote_k}"][arm] = {
                key: round(statistics.mean(
                    [r[key] for r in runs if r[key] is not None]), 3)
                for key in runs[0]
            }
            # シード間ばらつき（DとCの標準偏差）
            for key in ("D_recombination", "C_novel"):
                vals = [r[key] for r in runs if r[key] is not None]
                out[f"vote_k={vote_k}"][arm][key + "_sd"] = round(
                    statistics.pstdev(vals), 3) if len(vals) > 1 else None
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
