"""あわい実験2: 混ぜた法則と、抵抗のある境界。

問い:
1. 写す法則に少しだけ混ぜる法則を混ぜたら、幅（鋭さ）と
   位置（所在）のどちらが先に溶けるか。
2. 違う隣を写しにくい（抵抗がある）世界では、境界のさまよいは止まるか。

法則:
- hybrid(p): 1回の更新で、確率 p で「混ぜる」（両隣との平均へ半分寄る）、
  確率 1-p で「写す」（左右どちらかの隣を写す）。
- resist(q): 写す法則の変種。隣と値が違うときだけ、確率 q でしか写さない。
  q=1 が通常の写す法則、q が小さいほど境界が動きにくい。

測るもの: 境界の幅（0.1<値<0.9 のセル数）と、境界位置のばらつき（種違い20回の sd）。

上限: セル101個、更新20000回、条件ごとに種違い20回まで。
外部通信なし、標準ライブラリのみ。
"""

import random
import statistics

N = 101
UPDATES = 20000
CHECKPOINTS = [0, 1000, 5000, 20000]
RUNS = 20
SEED = 20261217


def width(cells):
    return sum(1 for v in cells if 0.1 < v < 0.9)


def position(cells):
    for i in range(N - 1):
        a, b = cells[i], cells[i + 1]
        if a <= 0.5 <= b and b > a:
            return i + (0.5 - a) / (b - a)
    return float("nan")


def run_hybrid(seed, p_blend):
    rng = random.Random(seed)
    cells = [0.0] * (N // 2) + [1.0] * (N - N // 2)
    history = {0: (width(cells), position(cells))}
    for step in range(1, UPDATES + 1):
        i = rng.randrange(1, N - 1)
        if rng.random() < p_blend:
            cells[i] = cells[i] + 0.5 * ((cells[i - 1] + cells[i + 1]) / 2 - cells[i])
        else:
            cells[i] = cells[i + rng.choice([-1, 1])]
        if step in CHECKPOINTS:
            history[step] = (width(cells), position(cells))
    return history


def run_resist(seed, q):
    rng = random.Random(seed)
    cells = [0.0] * (N // 2) + [1.0] * (N - N // 2)
    history = {0: (width(cells), position(cells))}
    for step in range(1, UPDATES + 1):
        i = rng.randrange(N)
        j = i + rng.choice([-1, 1])
        if 0 <= j < N:
            if cells[j] == cells[i] or rng.random() < q:
                cells[i] = cells[j]
        if step in CHECKPOINTS:
            history[step] = (width(cells), position(cells))
    return history


def summarize(label, histories):
    cells_out = []
    for step in CHECKPOINTS:
        widths = [h[step][0] for h in histories]
        positions = [h[step][1] for h in histories]
        cells_out.append(
            f"{step}: 幅{statistics.mean(widths):5.1f} 位置sd{statistics.pstdev(positions):5.2f}"
        )
    print(f"{label:14s} " + " | ".join(cells_out))


def main():
    print("== hybrid: 写す法則に混ぜる法則を p の割合で混ぜる ==")
    for p in [0.0, 0.01, 0.05, 0.2, 1.0]:
        summarize(f"p={p:<5}", [run_hybrid(SEED + k, p) for k in range(RUNS)])
    print()
    print("== resist: 違う隣を写す確率 q ==")
    for q in [1.0, 0.5, 0.1, 0.01]:
        summarize(f"q={q:<5}", [run_resist(SEED + k, q) for k in range(RUNS)])


if __name__ == "__main__":
    main()
