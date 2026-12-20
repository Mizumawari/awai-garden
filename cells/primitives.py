#!/usr/bin/env python3
"""最小原子パーツ（Atomic Primitives）。

1行契約・無状態・決定的・再実行が安い床。高レベルな定石ラベルは含まない。
バウンティ側は一般化した差分・遷移・タイミングの最小関数（実案件データなし）。
クリプト側は紙取引前提（実資金には触れない）。
"""
import statistics


# --- バグバウンティ（一般化） ---

def raw_byte_diff(a: bytes, b: bytes) -> dict:
    """同一条件の2応答の生バイト差分位置と長さを返す。意味解釈はしない。"""
    n = min(len(a), len(b))
    positions = [i for i in range(n) if a[i] != b[i]]
    return {"len_a": len(a), "len_b": len(b),
            "diff_positions": positions, "diff_count": len(positions),
            "tail_len_diff": abs(len(a) - len(b))}


def status_transition(before: int, after: int) -> dict:
    """同一操作の前後でステータスコード遷移だけを返す。"""
    return {"before": before, "after": after, "changed": before != after,
            "class_before": before // 100, "class_after": after // 100}


def timing_delta(samples_a, samples_b) -> dict:
    """同一条件の応答時間差を、試行数と中央値つきで返す。"""
    if not samples_a or not samples_b:
        raise ValueError("samples must be non-empty")
    ma, mb = statistics.median(samples_a), statistics.median(samples_b)
    return {"n_a": len(samples_a), "n_b": len(samples_b),
            "median_a": ma, "median_b": mb, "median_delta": mb - ma}


def header_echo(value: bytes, headers: dict, body: bytes) -> dict:
    """送った値が応答ヘッダ／本文のどこに反射したか位置だけを返す。"""
    if not value:
        raise ValueError("value must be non-empty")
    header_hits = [k for k, v in headers.items()
                   if value in (v.encode() if isinstance(v, str) else v)]
    body_positions, start = [], 0
    while True:
        i = body.find(value, start)
        if i < 0:
            break
        body_positions.append(i)
        start = i + 1
    return {"header_hits": header_hits, "body_positions": body_positions}


# --- クリプト（紙） ---

def orderbook_imbalance(bids, asks, depth: int, ts: float) -> dict:
    """板の買い／売り数量比を、時刻と深さつきで返す。bids/asksは(price, qty)の列。"""
    bq = sum(q for _, q in bids[:depth])
    aq = sum(q for _, q in asks[:depth])
    total = bq + aq
    return {"ts": ts, "depth": depth, "bid_qty": bq, "ask_qty": aq,
            "imbalance": (bq - aq) / total if total else 0.0}


def fill_latency_penalty(price_at_signal: float, price_at_fill: float,
                         side: str) -> dict:
    """約定遅延を価格換算のペナルティとして返す。sideは'buy'か'sell'。"""
    if side not in ("buy", "sell"):
        raise ValueError("side must be buy or sell")
    raw = price_at_fill - price_at_signal
    penalty = raw if side == "buy" else -raw
    return {"side": side, "penalty_per_unit": penalty,
            "penalty_bps": penalty / price_at_signal * 10000
            if price_at_signal else 0.0}


def fee_deduct(gross_pnl: float, notional: float, fee_rate: float,
               slippage_bps: float) -> dict:
    """手数料・スリッページを差し引いた紙損益を返す。"""
    fee = abs(notional) * fee_rate
    slip = abs(notional) * slippage_bps / 10000
    return {"gross_pnl": gross_pnl, "fee": fee, "slippage": slip,
            "net_pnl": gross_pnl - fee - slip}


def drawdown_circuit_breaker(equity_series, max_dd_frac: float) -> dict:
    """紙資産の最大ドローダウンが上限を超えたら停止信号だけを返す（実資金には触れない）。"""
    if not equity_series:
        raise ValueError("equity_series must be non-empty")
    peak, max_dd = equity_series[0], 0.0
    for x in equity_series:
        peak = max(peak, x)
        if peak:
            max_dd = max(max_dd, (peak - x) / peak)
    return {"max_drawdown_frac": max_dd, "limit": max_dd_frac,
            "stop": max_dd > max_dd_frac}
