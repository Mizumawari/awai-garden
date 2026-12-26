#!/usr/bin/env python3
"""自己改善ループ3周目 候補②: oracle上限確認。

事前登録: preregistration.md（実行前固定）。土台は2周目
holder_slotalloc_experiment.py の複写で、変更は次のみ:
- アーム iso_oracle（t=3200にA×B束(0,4) u=U_INITをメモリー全員へ直接注入）と
  iso_oracle_max（感度: 交差4束 u=U_MAXでメモリー全員の束を置換）を
  ARMS末尾に追加（isoのRNG条件は不変）。
- 実行は10シード（0〜9）・vote_k=28のみ、iso/iso_oracle/iso_oracle_max。
シャドウ本番・milieu定義・細胞閾値は変更しない。

以下は複写元の説明:
実験10: 保持者集団の形成（事前クローン選択／束一致度ゲート／形成期の共起共有）。

設計と封をした予想: journal/2026-12-20-holder-formation-experiment.md

実験8の土台を再利用。隔離メモリー20個体（共有上書きから隔離、TTLなし）＋
中命180個体（TTL600・功利的延命）に、増幅なし／クローン増殖型／
リクルート重み増幅型を比べる。対照は実験8 base／layered。
遅延再結合DはA側(0,1)とB側(4,5)が1〜3ステップずれて現れる。

全アーム検出器200個体・4800ステップで総評価回数を揃える。
初期の線形重みはシードごとに全アーム共通。同一入力再生。LLMは呼ばない。
"""
import json
import random
import statistics
import sys
from collections import deque

DIMS = 12
POP = 200
T = 4800
REGIME = 1600
CORE_N = 150
SCORE_THETA = 0.6
RESIDUAL_LO = 0.2
WINDOW = 3
FORM_COUNT = 4
MAX_BUNDLES = 3
U_INIT = 1.2
U_MAX = 2.0
TTL = 600
PATTERNS = {
    "A": ((0, 1, 2), 1.0),
    "B": ((4, 5, 6), 1.0),
    "C": ((8, 9, 10), 1.0),
    "P1": ((0, 1), 1.0),
    "P2": ((4, 5), 1.0),
}
ARMS = ["iso", "iso_preclone", "iso_consensus", "iso_shared",
        "iso_replace", "iso_slotalloc", "iso_oracle", "iso_oracle_max"]
SLOT_ALLOC_MEMORY = False  # iso_slotalloc のときだけ run() が立てる
MEMORY_N = 20          # 隔離メモリー個体数（Core内先頭）
AMP_TRIGGER = 5        # 中信号: メモリー同時投票がこの数以上で増幅
CLONE_MAX_DST = 30     # クローン展開先の上限
CLONE_COOLDOWN = 200   # 展開クールダウン（暴走防止ゲート）
RECRUIT_WEIGHT_MAX = 4.0
TRACE_DECAY = 0.75
# 層: (束スロット上限, TTL(None=減衰なし), 功利的延命か)
LAYER_CFG = {
    "base": (MAX_BUNDLES, TTL, False),
    "short": (0, None, False),
    "mid": (MAX_BUNDLES, TTL, True),
    "long": (MAX_BUNDLES, None, False),
    "memory": (MAX_BUNDLES, None, False),
}
WINDOWS = (1, 2, 3, 6)
VOTE_KS = [28, 20]


def group(d):
    return d // 4


def random_weights(rng):
    k = rng.choice((2, 3, 3, 4))
    w = [0.0] * DIMS
    for d in rng.sample(range(DIMS), k):
        w[d] = rng.uniform(0.5, 1.0)
    s = sum(w)
    return [x / s for x in w]


def random_pairs(rng):
    """グループ制約なしのランダムペア3つ（固定注入）。"""
    pairs = []
    while len(pairs) < 3:
        i, j = rng.sample(range(DIMS), 2)
        pairs.append([min(i, j), max(i, j), rng.uniform(1.2, 2.0), 0])
    return pairs


class Detector:
    __slots__ = ("w", "pairs", "prev_ok", "cool", "hits", "false_fires",
                 "trace", "cooccur", "residual_hist", "trace_decay", "lifespan",
                 "last_contrib", "layer", "window", "max_bundles", "ttl")

    def __init__(self, w, pairs, layer="base", window=WINDOW):
        self.w = w
        self.pairs = pairs  # [i, j, u, last_used]
        self.prev_ok = False
        self.cool = 0
        self.hits = 0
        self.false_fires = 0
        self.layer = layer
        self.window = window
        self.max_bundles, self.ttl, self.lifespan = LAYER_CFG[layer]
        self.trace = deque(maxlen=window)  # 過去の活性 {dim: amp}
        self.cooccur = {}
        self.residual_hist = deque()  # (t, frozenset dims)
        self.trace_decay = False
        self.last_contrib = []

    def score(self, active):
        s = sum(self.w[d] * a for d, a in active.items())
        self.last_contrib = []
        if len(active) < 2:
            return s
        for idx, (i, j, u, _) in enumerate(self.pairs):
            best = 0.0
            if i in active and j in active:
                best = active[i] * active[j]
            n = len(self.trace)
            for k, past in enumerate(self.trace):
                lag = n - k
                f = TRACE_DECAY ** lag if self.trace_decay else 1.0
                if i in active and j in past:
                    best = max(best, active[i] * past[j] * f)
                if j in active and i in past:
                    best = max(best, active[j] * past[i] * f)
            if best > 0:
                self.last_contrib.append(idx)
            s += u * best
        return s

    def step(self, active):
        sc = self.score(active)
        ok = sc >= SCORE_THETA
        fired = ok and self.prev_ok and self.cool == 0
        self.prev_ok = ok
        if self.cool > 0:
            self.cool -= 1
        if fired:
            self.cool = 5
            self.prev_ok = False
        self.trace.append(dict(active) if len(active) >= 2 else {})
        return fired, sc

    def record_residual(self, t, active):
        dims = frozenset(active)
        while self.residual_hist and t - self.residual_hist[0][0] > self.window:
            self.residual_hist.popleft()
        seen = set(dims)
        for _, past_dims in self.residual_hist:
            seen |= past_dims
        for i in dims:
            for j in seen:
                if i >= j:
                    continue
                key = (i, j)
                self.cooccur[key] = self.cooccur.get(key, 0) + 1
                self._maybe_form(key, t)
        self.residual_hist.append((t, dims))

    def _maybe_form(self, key, t):
        i, j = key
        for p in self.pairs:
            if p[0] == i and p[1] == j:
                if not self.lifespan:
                    p[2] = min(U_MAX, p[2] + 0.1)
                    p[3] = t
                return
        if self.cooccur[key] >= FORM_COUNT and len(self.pairs) < self.max_bundles:
            # スロット配分型: メモリーでは同一グループ束は最大2枠まで
            # （3枠目は異グループ束専用に予約）
            if (SLOT_ALLOC_MEMORY and self.layer == "memory"
                    and group(i) == group(j)
                    and sum(1 for p in self.pairs
                            if group(p[0]) == group(p[1])) >= 2):
                return
            self.pairs.append([i, j, U_INIT, t])

    def decay_bundles(self, t):
        if self.ttl is None:
            return
        kept = []
        for p in self.pairs:
            if t - p[3] > self.ttl:
                p[2] *= 0.5
                p[3] = t
            if p[2] >= 0.6:
                kept.append(p)
        self.pairs = kept


def spec_to_detector(spec, perm=None, layer="base", window=WINDOW):
    w, pairs = spec
    pairs = [list(p) for p in pairs]
    if perm is None:
        return Detector(list(w), pairs, layer, window)
    w2 = [0.0] * DIMS
    for d in range(DIMS):
        w2[perm[d]] = w[d]
    pairs2 = [[min(perm[i], perm[j]), max(perm[i], perm[j]), u, lu]
              for i, j, u, lu in pairs]
    return Detector(w2, pairs2, layer, window)


def detector_to_spec(det, perm=None):
    if perm is None:
        return (list(det.w), [list(p) for p in det.pairs])
    inv = [0] * DIMS
    for d in range(DIMS):
        inv[perm[d]] = d
    w = [det.w[perm[d]] for d in range(DIMS)]
    pairs = [[min(inv[i], inv[j]), max(inv[i], inv[j]), u, lu]
             for i, j, u, lu in det.pairs]
    return (w, pairs)


def mutate_spec(spec, rng, mutate_pairs):
    w, pairs = list(spec[0]), [list(p) for p in spec[1]]
    if rng.random() < 0.5:
        w[rng.randrange(DIMS)] = rng.uniform(0.0, 0.5)
        s = sum(w)
        if s > 0:
            w = [x / s for x in w]
    if mutate_pairs and rng.random() < 0.3 and pairs:
        idx = rng.randrange(len(pairs))
        i, j = rng.sample(range(DIMS), 2)
        pairs[idx] = [min(i, j), max(i, j), rng.uniform(1.2, 2.0), 0]
    return (w, pairs)


def make_stream(seed):
    rng = random.Random(seed)
    events, bursts = [], []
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
        if rng.random() < 0.012 and t + 8 < T:
            bursts.append((t, kind))
            if kind == "D":
                lag = rng.choice((1, 2, 3))
                seq = [dict() for _ in range(2 + lag + 2)]
                for s in (0, 1):
                    seq[s] = {0: 0.5, 1: 0.5}
                for s in (1 + lag, 2 + lag):
                    seq[s] = {4: 0.5, 5: 0.5}
                events.extend(seq)
                t += len(seq)
            else:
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
    det = spec_to_detector(spec)
    sig = []
    for kind in ("A", "B", "C"):
        dims, amp = PATTERNS[kind]
        sig.append("1" if det.score({d: amp for d in dims}) >= SCORE_THETA
                   else "0")
    # Dは遅延つき: A側をtraceに入れてB側で測る
    det.trace.append({0: 0.5, 1: 0.5})
    sig.append("1" if det.score({4: 0.5, 5: 0.5}) >= SCORE_THETA else "0")
    return "".join(sig)


def run(events, bursts, arm, seed, vote_k):
    global SLOT_ALLOC_MEMORY
    SLOT_ALLOC_MEMORY = (arm == "iso_slotalloc")
    rng = random.Random(seed * 15485863 + ARMS.index(arm) * 977 + vote_k)
    init_rng = random.Random(seed * 7919 + 5)
    weights = [random_weights(init_rng) for _ in range(POP)]
    pair_rng = random.Random(seed * 104729 + 11)
    init_pairs = [random_pairs(pair_rng) for _ in range(POP)]
    bundle_arm = True
    if arm == "base":
        layers = ["base"] * POP
    elif arm == "layered":
        # Core: 長命80+中命70 / Quarantine: 短命40+中命10（実験8再現）
        layers = (["long"] * 80 + ["mid"] * 70
                  + ["short"] * 40 + ["mid"] * 10)
    else:  # iso系: 隔離メモリー20(Core先頭) + 中命180
        layers = ["memory"] * MEMORY_N + ["mid"] * (POP - MEMORY_N)
    windows = [WINDOW] * POP
    memory_idx = set(range(MEMORY_N)) if arm.startswith("iso") else set()
    specs = [(weights[i], [])
             for i in range(POP)]

    perms = [None] * POP
    if True:
        group_perms = []
        for _ in range(4):
            p = list(range(DIMS))
            rng.shuffle(p)
            group_perms.append(p)
        perms = [None] * CORE_N + [group_perms[i % 4]
                                   for i in range(POP - CORE_N)]
    pop = [spec_to_detector(specs[i], perms[i], layers[i], windows[i]) for i in range(POP)]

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
        new = spec_to_detector(
            mutate_spec(src_spec, rng, mutate_pairs=False),
            perms[dst_idx], layers[dst_idx], windows[dst_idx])
        pop[dst_idx].w, pop[dst_idx].pairs = new.w, new.pairs
        if pop[dst_idx].max_bundles == 0:
            pop[dst_idx].pairs = []
        pop[dst_idx].prev_ok = False
        pop[dst_idx].cooccur = {}
        pop[dst_idx].residual_hist.clear()

    def niche_share(t, indices):
        indices = [i for i in indices if i not in memory_idx]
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

    clone_events = 0
    clone_dst_total = 0
    clone_last_t = -CLONE_COOLDOWN
    recruit_weight = RECRUIT_WEIGHT_MAX
    recruit_decay_events = 0
    slot_free_frac = None
    slot_free_non_short = None
    layer_votes = {"D": [0, {}], "C": [0, {}]}
    for t, active in enumerate(events):
        if t == 2 * REGIME:
            slot_free_frac = sum(1 for d in pop if len(d.pairs) < MAX_BUNDLES) / POP
            non_short = [d for d in pop if d.max_bundles > 0]
            slot_free_non_short = (sum(1 for d in non_short
                                       if len(d.pairs) < MAX_BUNDLES)
                                   / len(non_short))
        voters, det_scores, observations = [], [], []
        for i, det in enumerate(pop):
            obs = active
            if perms[i] is not None:
                obs = {perms[i][d]: a for d, a in active.items()}
            observations.append(obs)
            fired, sc = det.step(obs)
            det_scores.append(sc)
            if fired:
                voters.append(i)
        mem_voters = [i for i in voters if i in memory_idx]
        amp_active = False
        if arm == "iso_consensus" and mem_voters:
            from collections import Counter
            keys = Counter()
            for i in mem_voters:
                for pr in pop[i].pairs:
                    keys[(pr[0], pr[1])] += 1
            amp_active = bool(keys) and max(keys.values()) >= 3
        if amp_active:
            eff_votes = (len(voters)
                         + (recruit_weight - 1.0) * len(mem_voters))
        else:
            eff_votes = len(voters)
        system_fired = eff_votes >= vote_k
        if system_fired:
            kind = None
            start = None
            for s in range(t - 8, t + 1):
                if s in bursts_by_start:
                    start, kind = s, bursts_by_start[s]
            if kind in ("A", "B", "C", "D"):
                detected.setdefault(start, t - start)
                if kind in layer_votes:
                    layer_votes[kind][0] += 1
                    for i in voters:
                        lay = layers[i]
                        layer_votes[kind][1][lay] = layer_votes[kind][1].get(lay, 0) + 1
                for i in voters:
                    pop[i].hits += 1
                    history.append((t, i, True))
                    if pop[i].lifespan:
                        for idx in pop[i].last_contrib:
                            if idx < len(pop[i].pairs):
                                pop[i].pairs[idx][2] = min(U_MAX, pop[i].pairs[idx][2] + 0.1)
                                pop[i].pairs[idx][3] = t
            else:
                false_fires += 1
                if amp_active and recruit_weight > 1.0:
                    recruit_weight = max(1.0, recruit_weight * 0.5)
                    recruit_decay_events += 1
                if kind in ("P1", "P2"):
                    decoy_fires += 1
                for i in voters:
                    pop[i].false_fires += 1
                    history.append((t, i, False))
                    if bundle_arm:
                        for p in pop[i].pairs:
                            p[2] *= 0.8
        if bundle_arm:
            cond_ok = not system_fired
            if cond_ok:
                for i, det in enumerate(pop):
                    if (det.max_bundles > 0
                            and RESIDUAL_LO <= det_scores[i] < SCORE_THETA):
                        det.record_residual(t, observations[i])
        if (arm == "iso_clone" and not system_fired
                and len(mem_voters) >= AMP_TRIGGER
                and t - clone_last_t >= CLONE_COOLDOWN):
            src_pairs = []
            seen_keys = set()
            for i in mem_voters:
                for pr in pop[i].pairs:
                    key = (pr[0], pr[1])
                    if key not in seen_keys:
                        seen_keys.add(key)
                        src_pairs.append(list(pr))
            dsts = [i for i in range(POP)
                    if i not in memory_idx
                    and len(pop[i].pairs) < pop[i].max_bundles]
            rng.shuffle(dsts)
            dsts = dsts[:CLONE_MAX_DST]
            copied = 0
            for i in dsts:
                for pr in src_pairs:
                    if len(pop[i].pairs) >= pop[i].max_bundles:
                        break
                    if perms[i] is None:
                        cand = [pr[0], pr[1], pr[2], t]
                    else:
                        a, b = perms[i][pr[0]], perms[i][pr[1]]
                        cand = [min(a, b), max(a, b), pr[2], t]
                    if any(q[0] == cand[0] and q[1] == cand[1]
                           for q in pop[i].pairs):
                        continue
                    pop[i].pairs.append(cand)
                    copied += 1
            if copied:
                clone_events += 1
                clone_dst_total += len(dsts)
                clone_last_t = t
        if arm == "iso_preclone" and t == 2 * REGIME:
            from collections import Counter
            keys = Counter()
            for i in memory_idx:
                for pr in pop[i].pairs:
                    keys[(pr[0], pr[1])] += 1
            if keys:
                (ki, kj), _ = keys.most_common(1)[0]
                for i in memory_idx:
                    if len(pop[i].pairs) < pop[i].max_bundles and not any(
                            q[0] == ki and q[1] == kj for q in pop[i].pairs):
                        pop[i].pairs.append([ki, kj, U_INIT, t])
        if arm == "iso_replace" and t == 2 * REGIME:
            # 置換型（1周目と同定義）: 最頻束を持たないメモリー個体は
            # 空きがあれば追加、無ければu最小の既存束を置換する
            from collections import Counter
            keys = Counter()
            for i in memory_idx:
                for pr in pop[i].pairs:
                    keys[(pr[0], pr[1])] += 1
            if keys:
                (ki, kj), _ = keys.most_common(1)[0]
                for i in memory_idx:
                    if any(q[0] == ki and q[1] == kj for q in pop[i].pairs):
                        continue
                    if len(pop[i].pairs) < pop[i].max_bundles:
                        pop[i].pairs.append([ki, kj, U_INIT, t])
                    elif pop[i].pairs:
                        worst = min(range(len(pop[i].pairs)),
                                    key=lambda idx: pop[i].pairs[idx][2])
                        pop[i].pairs[worst] = [ki, kj, U_INIT, t]
        if arm == "iso_oracle" and t == 2 * REGIME:
            # oracle: 真のA×B束(0,4)をu=U_INITでメモリー全員へ直接入れる。
            # 空きがあれば追加、無ければu最小の既存束を置換（置換型と同じ入れ方）
            for i in memory_idx:
                if any(q[0] == 0 and q[1] == 4 for q in pop[i].pairs):
                    continue
                if len(pop[i].pairs) < pop[i].max_bundles:
                    pop[i].pairs.append([0, 4, U_INIT, t])
                elif pop[i].pairs:
                    worst = min(range(len(pop[i].pairs)),
                                key=lambda idx: pop[i].pairs[idx][2])
                    pop[i].pairs[worst] = [0, 4, U_INIT, t]
        if arm == "iso_oracle_max" and t == 2 * REGIME:
            # 感度・絶対上限: メモリー全員の束を交差4束(u=U_MAX)で置き換える
            # （スロット上限3を超える非現実的条件。主判定には使わない）
            for i in memory_idx:
                pop[i].pairs = [[0, 4, U_MAX, t], [0, 5, U_MAX, t],
                                [1, 4, U_MAX, t], [1, 5, U_MAX, t]]
        if arm == "iso_shared" and t < 2 * REGIME and t > 0 and t % 200 == 0:
            from collections import Counter
            pooled = Counter()
            for i in memory_idx:
                for k, v in pop[i].cooccur.items():
                    pooled[k] += v
            for (ki, kj), v in pooled.items():
                if v < 40:
                    continue
                for i in memory_idx:
                    if len(pop[i].pairs) < pop[i].max_bundles and not any(
                            q[0] == ki and q[1] == kj for q in pop[i].pairs):
                        pop[i].pairs.append([ki, kj, U_INIT, t])
        if t == 0 or t % 200 != 0:
            continue
        if bundle_arm:
            for det in pop:
                det.decay_bundles(t)
        if arm == "iso_consensus":
            recruit_weight = min(RECRUIT_WEIGHT_MAX, recruit_weight + 0.5)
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
        worst_c = sorted((i for i in core if i not in memory_idx),
                         key=lambda i: sc_c[i])[:5]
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
    all_pairs = []
    cross_ab = 0
    for i in range(POP):
        spec = detector_to_spec(pop[i], perms[i])
        all_pairs.extend(spec[1])
        if any({p[0], p[1]} & {0, 1} and {p[0], p[1]} & {4, 5}
               for p in spec[1]):
            cross_ab += 1
    same_group = (sum(1 for p in all_pairs if group(p[0]) == group(p[1]))
                  / len(all_pairs)) if all_pairs else None
    mem_cross = None
    if memory_idx:
        mem_cross = sum(
            1 for i in memory_idx
            if any({q[0], q[1]} & {0, 1} and {q[0], q[1]} & {4, 5}
                   for q in detector_to_spec(pop[i], perms[i])[1])
        ) / len(memory_idx)
    return {
        "A": rate(0, REGIME, {"A"}),
        "B": rate(REGIME, 2 * REGIME, {"B"}),
        "D_delayed": rate(2 * REGIME, T, {"D"}),
        "C_novel": rate(2 * REGIME, T, {"C"}),
        "false_per_1000": false_fires / T * 1000,
        "decoy_fires_per_run": decoy_fires,
        "signature_kinds": len(set(sigs)),
        "pairs_per_detector": len(all_pairs) / POP,
        "same_group_pair_frac": same_group,
        "cross_ab_holder_frac": cross_ab / POP,
        "detector_evaluations": POP * T,
        "slot_free_frac_regime3": slot_free_frac,
        "slot_free_non_short_regime3": slot_free_non_short,
        "memory_cross_ab_frac": mem_cross,
        "clone_events": clone_events,
        "clone_dst_total": clone_dst_total,
        "recruit_weight_final": recruit_weight,
        "recruit_decay_events": recruit_decay_events,
        **{f"{kind}_votes_{lay}": (layer_votes[kind][1].get(lay, 0)
                                   / layer_votes[kind][0]
                                   if layer_votes[kind][0] else None)
           for kind in ("D", "C")
           for lay in ("short", "mid", "long", "base", "memory")},
    }


def main():
    # 安い確認: 10シード（0〜9）・vote_k=28のみ・3アーム（事前登録どおり）
    seeds = list(range(10))
    if len(sys.argv) > 1 and sys.argv[1] == "--smoke":
        seeds = [1000]
    vote_k = 28
    arms = ["iso", "iso_oracle", "iso_oracle_max"]
    out = {}
    for arm in arms:
        runs = []
        for seed in seeds:
            events, bursts = make_stream(seed)
            runs.append(run(events, bursts, arm, seed, vote_k))
        agg = {
            key: (round(statistics.mean(
                [r[key] for r in runs if r[key] is not None]), 3)
                if any(r[key] is not None for r in runs) else None)
            for key in runs[0]
        }
        for key in ("D_delayed", "C_novel"):
            vals = [r[key] for r in runs if r[key] is not None]
            agg[key + "_sd"] = round(
                statistics.pstdev(vals), 3) if len(vals) > 1 else None
            agg[key + "_per_seed"] = [round(v, 3) for v in vals]
        out[arm] = agg
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
