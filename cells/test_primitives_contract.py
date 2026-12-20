#!/usr/bin/env python3
"""primitives.py と contract.py の最小テスト。実行: python3 test_primitives_contract.py"""
import copy
import primitives as P
from contract import check_envelope


def main():
    # バウンティ側
    assert P.raw_byte_diff(b"abc", b"axc")["diff_positions"] == [1]
    assert P.raw_byte_diff(b"abc", b"abc")["diff_count"] == 0
    assert P.status_transition(200, 404)["changed"] is True
    assert P.status_transition(200, 201)["class_after"] == 2
    assert P.timing_delta([1, 2, 3], [4, 5, 6])["median_delta"] == 3
    e = P.header_echo(b"xyz", {"X-A": "qxyzq"}, b"axyzbxyz")
    assert e["header_hits"] == ["X-A"] and e["body_positions"] == [1, 5]
    # クリプト紙側
    ob = P.orderbook_imbalance([(100, 3)], [(101, 1)], depth=1, ts=0.0)
    assert abs(ob["imbalance"] - 0.5) < 1e-9
    assert P.fill_latency_penalty(100, 101, "buy")["penalty_per_unit"] == 1
    assert P.fill_latency_penalty(100, 101, "sell")["penalty_per_unit"] == -1
    fd = P.fee_deduct(10, 1000, 0.001, 5)
    assert abs(fd["net_pnl"] - (10 - 1 - 0.5)) < 1e-9
    assert P.drawdown_circuit_breaker([100, 90, 95], 0.05)["stop"] is True
    assert P.drawdown_circuit_breaker([100, 99], 0.05)["stop"] is False

    # L1チェッカー: 正常系
    env = {
        "id": "e1", "from": "quarantine", "to": "adjacent",
        "domain": "crypto_paper",
        "requires": {"source_group": "g1", "withheld": ["core_metrics"],
                     "budget_used": 3, "ttl_steps": 100},
        "invariants": ["no_live_funds", "immutable_l0"],
        "ensures": ["net_pnl > 0 after fees on holdout"],
        "evidence": {"commit": "abc", "command": "python3 x.py",
                     "seed_range": "0-29", "artifact_hash": "deadbeef"},
        "spec_gaps": ["slippage model is linear only"],
    }
    assert check_envelope(env, budget_cap=10)["ok"] is True
    # 異常系: 各reject理由
    cases = []
    e2 = copy.deepcopy(env); e2["spec_gaps"] = []; cases.append(e2)
    e2 = copy.deepcopy(env); e2["requires"]["withheld"] = []; cases.append(e2)
    e2 = copy.deepcopy(env); e2["invariants"] = []; cases.append(e2)
    e2 = copy.deepcopy(env); e2["requires"]["budget_used"] = 99; cases.append(e2)
    e2 = copy.deepcopy(env); del e2["evidence"]; cases.append(e2)
    e2 = copy.deepcopy(env); e2["domain"] = "live"; cases.append(e2)
    for c in cases:
        r = check_envelope(c, budget_cap=10)
        assert r["ok"] is False and r["reasons"], r
    print("all tests passed")


if __name__ == "__main__":
    main()
