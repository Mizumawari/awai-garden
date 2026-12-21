#!/usr/bin/env python3
"""液性層（milieu）v0.1 シャドウ実装。

有機性の最小定義: 観測は独立なまま保ち、発火しやすさ（閾値）と
回復コストだけを遅い共有状態で結ぶ。共有するのはスカラーだけ。
中身（特徴量・仮説テキスト）は混ぜない。

シャドウ運転: 既存細胞の発火挙動は変えず、would_fire を並べて記録する。
反証条件: 1〜2週間で空振り率が下がらない／拾うべき事象を取りこぼす／
パラメータを人間が毎回いじらないと安定しない、のいずれかで捨てる。
"""
import json
import math
import os
import time

STATE_PATH = os.environ.get(
    "AWAI_MILIEU_STATE",
    os.path.join(os.path.dirname(__file__), "state", "milieu.json"),
)

ALPHA = 0.3        # arousal の感度寄与
BETA = 0.5         # fatigue の抑制寄与
THETA_BASE = 1.0
THETA_MAX = 1.0    # deviation上限1.0以下に抑える（ロックアウト防止、issue #4）
AROUSAL_TAU = 6 * 3600.0    # 興奮圧の減衰時定数（秒）
FATIGUE_TAU = 24 * 3600.0   # 疲労の回復時定数（秒）
ADD_CAP = 0.2      # 1回あたりの arousal 加算上限
TAG_FLOOR = 0.3    # 残響の下限: これを超えた未説明の違和感は保留キューへ残す


def default_state(now=None):
    return {
        "arousal": 0.0,
        "fatigue": 0.0,
        "phase": "observe",
        "empty_fire_streak": 0,
        "tag_floor": TAG_FLOOR,
        "residual_queue": [],
        "by_source": {},
        "last_updated": now if now is not None else time.time(),
        "last_wakeup_ts": None,
    }


def load(now=None):
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default_state(now)


def save(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def decay(state, now):
    dt = max(0.0, now - state["last_updated"])
    state["arousal"] *= math.exp(-dt / AROUSAL_TAU)
    state["fatigue"] *= math.exp(-dt / FATIGUE_TAU)
    for src in state["by_source"].values():
        src["deviation"] *= math.exp(-dt / AROUSAL_TAU)
        src["contribution"] = src.get("contribution", 0.0) * math.exp(-dt / AROUSAL_TAU)
    state["arousal"] = min(1.0, sum(
        src.get("contribution", 0.0) for src in state["by_source"].values()))
    state["last_updated"] = now
    return state


def arousal_other(state, source_group):
    """自分と同じ source_group の揺れを除いた興奮圧（自己増幅防止）。"""
    # 合計を1.0に丸めてから自系列を引くと飽和時に他系列寄与が消えるため直接合算する（issue #4）
    other = sum(
        src.get("contribution", 0.0)
        for key, src in state["by_source"].items()
        if key != source_group
    )
    return min(1.0, max(0.0, other))


def threshold(state, source_group, quarantine_exempt=False):
    # Quarantine は fatigue から免除し、予算上限・TTL・渡さないリストだけで縛る
    fatigue = 0.0 if quarantine_exempt else state["fatigue"]
    theta = THETA_BASE - ALPHA * arousal_other(state, source_group) \
        + BETA * fatigue
    return min(THETA_MAX, max(0.2, theta))


def observe(state, cell_id, source_group, deviation, now,
            is_hard_safety=False, residual_tag=0.0,
            quarantine_exempt=False):
    """細胞の出口。戻り値: dict(would_fire, theta, local_only)。

    deviation は 0..1 に正規化済みとする。is_hard_safety は
    fatigue を無視して必ず通す（決定的な安全経路）。
    """
    decay(state, now)
    deviation = min(1.0, max(0.0, deviation))
    theta = threshold(state, source_group, quarantine_exempt)
    would_fire = is_hard_safety or deviation >= theta
    # source_group 単位で最大1票: 同じ源の揺れは上書きし、加算は上限つき
    prev = state["by_source"].get(source_group, {}).get("deviation", 0.0)
    prev_contrib = state["by_source"].get(source_group, {}).get("contribution", 0.0)
    addition = min(ADD_CAP, max(0.0, deviation - prev) * 0.5)
    state["by_source"][source_group] = {
        "cell_id": cell_id, "deviation": deviation, "at": now,
        "contribution": prev_contrib + addition,
    }
    state["arousal"] = min(1.0, sum(
        src.get("contribution", 0.0) for src in state["by_source"].values()))
    # 残響の下限: 未説明の違和感は中央を起こさず低コスト保留キューへ
    retained = False
    if not would_fire and residual_tag > state.get("tag_floor", TAG_FLOOR):
        state.setdefault("residual_queue", []).append(
            {"cell_id": cell_id, "source_group": source_group,
             "residual_tag": residual_tag, "at": now})
        state["residual_queue"] = state["residual_queue"][-100:]
        retained = True
    return {"would_fire": would_fire, "theta": round(theta, 4),
            "local_only": not would_fire, "residual_retained": retained}


def record_wakeup(state, now, empty):
    """中央を起こした記録。空振りは fatigue を大きく上げる。"""
    decay(state, now)
    state["fatigue"] = min(1.0, state["fatigue"] + (0.4 if empty else 0.15))
    state["empty_fire_streak"] = state["empty_fire_streak"] + 1 if empty else 0
    state["last_wakeup_ts"] = now
    state["phase"] = "consolidate" if state["fatigue"] >= 0.9 else "observe"
    return state


if __name__ == "__main__":
    # 簡易スモーク（本番状態は触らない）
    os.environ["AWAI_MILIEU_STATE"] = "/tmp/milieu-smoke.json"
    s = default_state(now=0.0)
    print(observe(s, "world-pulse", "world", 0.3, now=0.0))
    print(observe(s, "stir", "stir", 0.9, now=60.0))
    print(observe(s, "flag", "signal", 0.0, now=120.0, is_hard_safety=True))
    record_wakeup(s, now=180.0, empty=True)
    print(json.dumps(s, ensure_ascii=False))
