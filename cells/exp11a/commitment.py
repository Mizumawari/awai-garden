#!/usr/bin/env python3
"""実験11A 本番生成規則の秘匿手続き（コミットメント方式）。

本番の生成パラメータ・評価シードは公開repoに置かない。保持者
（D/E生成セッションとは別の主体。例: ほとり／Codex／本人）が
repo外で保持し、実行前に sha256 コミットメントだけを公開する。

順序（PREREG.md 参照）:
  1. DSL・評価規則・初期センサー・生成プロトコルをハッシュ固定
  2. 保持者が commitment（本モジュールで計算）をrepoへ公開
  3. D/E生成（保持者の規則・シードへ触れない独立セッション）
  4. 候補ASTをハッシュ固定
  5. 保持者が params/seeds/salt を開示し、commitment と照合
  6. 照合一致後にのみ採点し、開示内容を公開して再現可能にする

限界: 保持者と生成主体が同一なら秘匿は手続き上のものでしかない。
その場合は結果報告に明記する（暗号学的な分離ではない）。
salt は保持者が生成する十分に長いランダム文字列で、開示まで秘匿。
"""
import hashlib
import json

COMMITMENT_VERSION = "exp11a-commitment-v1"


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def make_commitment(params, eval_seeds, salt):
    """公開してよいコミットメント dict を返す。params/seeds/salt
    自体は含めない。"""
    if not isinstance(salt, str) or len(salt) < 32:
        raise ValueError("salt must be a string of length >= 32")
    if not eval_seeds or len(set(eval_seeds)) != len(eval_seeds):
        raise ValueError("eval_seeds must be non-empty and unique")
    payload = {"version": COMMITMENT_VERSION, "params": params,
               "eval_seeds": list(eval_seeds), "salt": salt}
    digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
    return {"version": COMMITMENT_VERSION, "commitment_sha256": digest,
            "n_eval_seeds": len(eval_seeds)}


def verify_commitment(commitment, params, eval_seeds, salt):
    """開示内容が事前公開コミットメントと一致するか照合する。"""
    try:
        expected = make_commitment(params, eval_seeds, salt)
    except (ValueError, TypeError):
        return False
    return (commitment.get("version") == COMMITMENT_VERSION
            and commitment.get("commitment_sha256")
            == expected["commitment_sha256"]
            and commitment.get("n_eval_seeds") == len(eval_seeds))
