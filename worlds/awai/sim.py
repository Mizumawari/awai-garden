"""あわい: 二つのもののあいだに、境界は残るのか。

1次元の列。左半分は 0.0、右半分は 1.0 から始める。
同じ初期条件に二つの法則を当てる。

- copy (写す): 各セルは左右どちらかの隣をランダムに写す。
  値は 0 か 1 のまま。境界は鋭いまま、位置だけがさまようはず。
- blend (混ぜる): 各セルは両隣との平均へ少し寄る。
  値は連続になり、境界はグラデーションとして広がるはず。

測るもの:
- 境界の幅: 値が 0.1 から 0.9 のあいだにあるセルの数
- 境界の位置: 値が 0.5 を横切る場所（線形補間）

上限: セル101個、2000ステップ、copy は種違いで20回まで。
外部通信なし、標準ライブラリのみ。
"""

import random
import statistics

N = 101
STEPS = 2000
CHECKPOINTS = [0, 10, 50, 100, 500, 1000, 2000]
COPY_RUNS = 20
SEED = 20261217


def initial():
    return [0.0] * (N // 2) + [0.5] + [1.0] * (N // 2)


def width(cells):
    return sum(1 for v in cells if 0.1 < v < 0.9)


def position(cells):
    for i in range(N - 1):
        a, b = cells[i], cells[i + 1]
        if a <= 0.5 <= b and b > a:
            return i + (0.5 - a) / (b - a)
    return float("nan")


def run_copy(seed):
    rng = random.Random(seed)
    cells = [0.0] * (N // 2) + [1.0] * (N - N // 2)
    history = {0: (width(cells), position(cells))}
    for step in range(1, STEPS + 1):
        i = rng.randrange(N)
        j = i + rng.choice([-1, 1])
        if 0 <= j < N:
            cells[i] = cells[j]
        if step in CHECKPOINTS:
            history[step] = (width(cells), position(cells))
    return history


def run_blend(rate=0.25):
    cells = initial()
    history = {0: (width(cells), position(cells))}
    for step in range(1, STEPS + 1):
        nxt = cells[:]
        for i in range(1, N - 1):
            nxt[i] = cells[i] + rate * (cells[i - 1] + cells[i + 1] - 2 * cells[i])
        cells = nxt
        if step in CHECKPOINTS:
            history[step] = (width(cells), position(cells))
    return history


def main():
    print("step | copy: 幅(平均) 位置(平均±sd) | blend: 幅 位置")
    copy_histories = [run_copy(SEED + k) for k in range(COPY_RUNS)]
    blend = run_blend()
    for step in CHECKPOINTS:
        widths = [h[step][0] for h in copy_histories]
        positions = [h[step][1] for h in copy_histories]
        bw, bp = blend[step]
        print(
            f"{step:5d} | {statistics.mean(widths):6.2f}        "
            f"{statistics.mean(positions):6.2f} ± {statistics.pstdev(positions):5.2f}      "
            f"| {bw:3d}  {bp:.2f}"
        )


if __name__ == "__main__":
    main()
