#!/usr/bin/env python3
"""milieu.py 回帰テスト（issue #4: ロックアウトとスケール不整合）。"""
import milieu

def test_no_lockout():
    s = milieu.default_state(now=0.0)
    for _ in range(5):
        milieu.record_wakeup(s, now=0.0, empty=True)
    theta = milieu.threshold(s, "x")
    assert theta <= 1.0, theta
    out = milieu.observe(s, "c", "x", 1.0, now=0.0)
    assert out["would_fire"], out

def test_arousal_other_scale():
    s = milieu.default_state(now=0.0)
    milieu.observe(s, "a", "srcA", 1.0, now=0.0)
    milieu.observe(s, "b", "srcB", 1.0, now=0.0)
    # 自系列の生deviation(1.0)で他系列寄与まで消えないこと
    assert milieu.arousal_other(s, "srcA") > 0.0, s
    assert milieu.arousal_other(s, "srcB") > 0.0, s

def test_quarantine_exempt_and_hard_safety():
    s = milieu.default_state(now=0.0)
    for _ in range(5):
        milieu.record_wakeup(s, now=0.0, empty=True)
    assert milieu.threshold(s, "q", quarantine_exempt=True) <= 1.0
    out = milieu.observe(s, "f", "signal", 0.0, now=0.0, is_hard_safety=True)
    assert out["would_fire"]

if __name__ == "__main__":
    test_no_lockout(); test_arousal_other_scale(); test_quarantine_exempt_and_hard_safety()
    print("test_milieu: all passed")
