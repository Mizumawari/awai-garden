#!/usr/bin/env python3
"""Contract Envelope の L1 決定的スキーマ検査（LLMゼロ）。

必須欠落・spec_gaps空・withheld未記入・invariants違反・予算超過を機械的に reject する。
milieu.json への適用はしない（シャドウ・ベースライン保護のため）。
"""
DOMAINS = {"bug_bounty", "crypto_paper", "synthetic"}
REQUIRED_TOP = ("id", "from", "to", "domain", "requires", "invariants",
                "ensures", "evidence", "spec_gaps")
REQUIRED_REQUIRES = ("source_group", "withheld", "budget_used", "ttl_steps")
REQUIRED_EVIDENCE = ("commit", "command", "seed_range", "artifact_hash")
# domain ごとに必須の不変条件
REQUIRED_INVARIANTS = {
    "bug_bounty": {"scope_allowlist_only"},
    "crypto_paper": {"no_live_funds"},
    "synthetic": set(),
}


def check_envelope(env: dict, budget_cap: float) -> dict:
    """Envelope を検査し {"ok": bool, "reasons": [...]} を返す。決定的・無状態。"""
    reasons = []
    if not isinstance(env, dict):
        return {"ok": False, "reasons": ["envelope is not an object"]}
    for k in REQUIRED_TOP:
        if k not in env:
            reasons.append(f"missing required field: {k}")
    domain = env.get("domain")
    if domain is not None and domain not in DOMAINS:
        reasons.append(f"unknown domain: {domain}")
    req = env.get("requires") or {}
    if not isinstance(req, dict):
        reasons.append("requires is not an object")
        req = {}
    for k in REQUIRED_REQUIRES:
        if k not in req:
            reasons.append(f"missing requires.{k}")
    if "withheld" in req and not req["withheld"]:
        reasons.append("requires.withheld is empty")
    budget = req.get("budget_used")
    if isinstance(budget, (int, float)) and budget > budget_cap:
        reasons.append(f"budget_used {budget} exceeds cap {budget_cap}")
    inv = env.get("invariants") or []
    if domain in REQUIRED_INVARIANTS:
        missing = REQUIRED_INVARIANTS[domain] - set(inv)
        for m in sorted(missing):
            reasons.append(f"missing required invariant for {domain}: {m}")
    ev = env.get("evidence") or {}
    if not isinstance(ev, dict):
        reasons.append("evidence is not an object")
        ev = {}
    for k in REQUIRED_EVIDENCE:
        if not ev.get(k):
            reasons.append(f"missing evidence.{k}")
    gaps = env.get("spec_gaps")
    if not gaps or (isinstance(gaps, list)
                    and not any(str(g).strip() for g in gaps)):
        reasons.append("spec_gaps is empty")
    if not env.get("ensures"):
        reasons.append("ensures is empty")
    return {"ok": not reasons, "reasons": reasons}
