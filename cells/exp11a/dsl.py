#!/usr/bin/env python3
"""実験11A DSL解釈器（非採点スモーク用基盤）。

候補センサーは dict のASTでのみ表現する。任意コード・文字列評価・外部通信は
表現手段自体が無い。検証（validate）は機械的に以下を reject する:
  - 未知の演算 / 構造不正 / 非有限定数
  - 未来参照（shift/diff の lag < 0）
  - 演算数 > MAX_OPS（var/const の葉は数えない）
  - 履歴参照 > MAX_HISTORY（lookback の静的計算）
評価は決定的で、未定義区間（履歴不足・ゼロ除算）は None となり、
比較は False に倒れる（発火しない）。

演算: var, const, shift, diff, ratio, rolling_mean, rolling_std,
      count_since_last, gt, lt, ge, le, and, or, not
count_since_last は直近 MAX_HISTORY ステップだけを探し、見つからなければ
MAX_HISTORY に飽和する（履歴上限と両立させるための定義。事前登録で要確認）。
"""
import math

MAX_OPS = 12
MAX_HISTORY = 128

_NUMERIC_OPS = {"var", "const", "shift", "diff", "ratio",
                "rolling_mean", "rolling_std", "count_since_last"}
_BOOL_OPS = {"gt", "lt", "ge", "le", "and", "or", "not"}
ALL_OPS = _NUMERIC_OPS | _BOOL_OPS

DSL_SPEC = {
    "ops": sorted(ALL_OPS),
    "max_ops": MAX_OPS,
    "max_history": MAX_HISTORY,
    "future_reference": "forbidden (lag<0 rejected)",
    "arbitrary_code": "forbidden (dict AST only)",
    "undefined_value": "None; comparisons with None are False",
    "count_since_last_cap": MAX_HISTORY,
}


class DSLReject(ValueError):
    """候補がDSL規則に違反した（生成失敗として試行に記録する対象）。"""


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _check(node, n_channels):
    """(種別 'num'/'bool', 演算数, lookback) を返す。不正なら DSLReject。"""
    if not isinstance(node, dict) or set(node) - {"op", "args", "channel",
                                                  "value", "lag", "window"}:
        raise DSLReject(f"malformed node: {node!r:.80}")
    op = node.get("op")
    if op not in ALL_OPS:
        raise DSLReject(f"unknown op: {op!r}")
    args = node.get("args", [])
    if not isinstance(args, list):
        raise DSLReject("args must be a list")

    def children(expected, kind=None):
        if len(args) != expected:
            raise DSLReject(f"{op} expects {expected} args, got {len(args)}")
        out = [_check(a, n_channels) for a in args]
        if kind and any(k != kind for k, _, _ in out):
            raise DSLReject(f"{op} expects {kind} operands")
        return out

    if op == "var":
        ch = node.get("channel")
        if not _is_int(ch) or not (0 <= ch < n_channels):
            raise DSLReject(f"channel out of range: {ch!r}")
        if args:
            raise DSLReject("var takes no args")
        return "num", 0, 0
    if op == "const":
        v = node.get("value")
        if isinstance(v, bool) or not isinstance(v, (int, float)) \
                or not math.isfinite(v):
            raise DSLReject(f"const must be finite number: {v!r}")
        if args:
            raise DSLReject("const takes no args")
        return "num", 0, 0
    if op in ("shift", "diff"):
        lag = node.get("lag")
        if not _is_int(lag):
            raise DSLReject(f"{op} lag must be int")
        if lag < 0:
            raise DSLReject(f"future reference: {op} lag={lag}")
        if op == "diff" and lag == 0:
            raise DSLReject("diff lag must be >= 1")
        (_, ops, look), = children(1, "num")
        return "num", ops + 1, look + lag
    if op in ("rolling_mean", "rolling_std"):
        w = node.get("window")
        if not _is_int(w) or w < 1:
            raise DSLReject(f"{op} window must be int >= 1")
        (_, ops, look), = children(1, "num")
        return "num", ops + 1, look + (w - 1)
    if op == "ratio":
        (_, o1, l1), (_, o2, l2) = children(2, "num")
        return "num", o1 + o2 + 1, max(l1, l2)
    if op == "count_since_last":
        (_, ops, look), = children(1, "bool")
        return "num", ops + 1, look + MAX_HISTORY
    if op in ("gt", "lt", "ge", "le"):
        (_, o1, l1), (_, o2, l2) = children(2, "num")
        return "bool", o1 + o2 + 1, max(l1, l2)
    if op in ("and", "or"):
        (_, o1, l1), (_, o2, l2) = children(2, "bool")
        return "bool", o1 + o2 + 1, max(l1, l2)
    # not
    (_, ops, look), = children(1, "bool")
    return "bool", ops + 1, look


def validate(expr, n_channels):
    """候補ASTを検証し {'ops':n,'lookback':n} を返す。違反は DSLReject。
    トップレベルは bool（発火条件）でなければならない。"""
    if not _is_int(n_channels) or n_channels < 1:
        raise DSLReject("n_channels must be positive int")
    kind, ops, look = _check(expr, n_channels)
    if kind != "bool":
        raise DSLReject("top-level expression must be boolean")
    if ops > MAX_OPS:
        raise DSLReject(f"too many ops: {ops} > {MAX_OPS}")
    if look > MAX_HISTORY:
        raise DSLReject(f"history lookback {look} > {MAX_HISTORY}")
    return {"ops": ops, "lookback": look}


def _eval(node, series, t_len):
    """数値ノードは list[float|None]、boolノードは list[bool] を返す。"""
    op = node["op"]
    args = node.get("args", [])
    if op == "var":
        return [float(x) for x in series[node["channel"]]]
    if op == "const":
        return [float(node["value"])] * t_len
    if op == "shift":
        lag, src = node["lag"], _eval(args[0], series, t_len)
        return [src[t - lag] if t >= lag else None for t in range(t_len)]
    if op == "diff":
        lag, src = node["lag"], _eval(args[0], series, t_len)
        return [src[t] - src[t - lag]
                if t >= lag and src[t] is not None and src[t - lag] is not None
                else None for t in range(t_len)]
    if op == "ratio":
        a, b = _eval(args[0], series, t_len), _eval(args[1], series, t_len)
        return [x / y if x is not None and y not in (None, 0.0) else None
                for x, y in zip(a, b)]
    if op in ("rolling_mean", "rolling_std"):
        w, src = node["window"], _eval(args[0], series, t_len)
        out = []
        for t in range(t_len):
            if t + 1 < w or any(v is None for v in src[t + 1 - w:t + 1]):
                out.append(None)
                continue
            seg = src[t + 1 - w:t + 1]
            mean = sum(seg) / w
            if op == "rolling_mean":
                out.append(mean)
            else:
                out.append(math.sqrt(sum((v - mean) ** 2 for v in seg) / w))
        return out
    if op == "count_since_last":
        src = _eval(args[0], series, t_len)
        out, last = [], None
        for t in range(t_len):
            if src[t]:
                last = t
            out.append(min(t - last, MAX_HISTORY) if last is not None
                       else MAX_HISTORY)
        return out
    if op in ("gt", "lt", "ge", "le"):
        a, b = _eval(args[0], series, t_len), _eval(args[1], series, t_len)
        cmp_ = {"gt": lambda x, y: x > y, "lt": lambda x, y: x < y,
                "ge": lambda x, y: x >= y, "le": lambda x, y: x <= y}[op]
        return [bool(x is not None and y is not None and cmp_(x, y))
                for x, y in zip(a, b)]
    if op == "and":
        a, b = _eval(args[0], series, t_len), _eval(args[1], series, t_len)
        return [bool(x and y) for x, y in zip(a, b)]
    if op == "or":
        a, b = _eval(args[0], series, t_len), _eval(args[1], series, t_len)
        return [bool(x or y) for x, y in zip(a, b)]
    if op == "not":
        return [not x for x in _eval(args[0], series, t_len)]
    raise DSLReject(f"unknown op: {op!r}")  # validate済みなら到達しない


def evaluate(expr, series):
    """検証してから発火列 list[bool] を返す。series は channel×time。"""
    if not series or any(len(ch) != len(series[0]) for ch in series):
        raise DSLReject("series must be non-empty channels of equal length")
    validate(expr, len(series))
    return _eval(expr, series, len(series[0]))
