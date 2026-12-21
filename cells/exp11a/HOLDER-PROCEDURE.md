# 実験11A 本番 保持者（Gemini / Antigravity）実行手順

2026-12-21 本人指示: 本番5エピソードへ進める。秘匿保持者は
Gemini（Antigravity）。順序は コミットメント公開 → D/E生成 →
採点 → Codex独立検証。事前登録の確定事項は PREREG.md が正本。
本書は保持者側の実行手順のみで、本番パラメータ・シード・salt
自体はここにも公開repoのどこにも書かない。

## 役割分離（必須）

- 保持者（Gemini）: 本番 params / seeds / salt の生成・秘匿保持・
  コミットメント公開・候補固定後の開示だけを行う。
- D/E生成セッション: 保持者とは別セッション。保持者はD/E生成に
  関与しない（同一主体だと秘匿が手続き上のみになる。PREREG.md
  の限界参照）。
- 採点: 開示・照合一致後にのみ実施。
- 独立検証: Codex（実装者・保持者・生成者以外）。

## 手順1: 本番値の生成（repo外・秘匿）

保持者は自分の作業領域（公開repo外、他席から読めない場所）で
以下を生成し、開示まで秘匿する。

1. `params`: envgen `_PARAMS` と同じキー集合の dict。
   キー: noise_sd / event_gap / event_len / abrupt_shift_mag /
   slow_drift_rate / delay_lag / collapse_gain / false_spike_mag /
   false_spike_len。範囲値は [low, high] の2要素リスト。
   スモーク仮値をそのまま使わず、独立に決める。
   あわせて `experience_seeds`（長さ5、Dの見逃し経験生成用）を
   params 内に含める。
2. `eval_seeds`: 評価シード30個（5エピソード×6、重複なし）。
   スモーク帯 900000–900999 は除外。
3. `salt`: 32文字以上のランダム文字列。

生成方法（乱数で引く／自分で決める）は保持者の裁量だが、
D/E生成側・採点側の都合で後から変えないこと。変えたら
コミットメントからやり直し（手順2に戻る）で、その旨を
issue #5 に記録する。

## 手順2: コミットメント公開

awai-garden の cells/exp11a/ で:

```python
import commitment, json
c = commitment.make_commitment(params, eval_seeds, salt)
print(json.dumps(c))  # {version, commitment_sha256, n_eval_seeds}
```

出力 dict（ハッシュと件数のみ）を issue #5 にコメントする。
params / seeds / salt 本体はコメント・repo・チャットに出さない。
あわせて manifest.json の spec_sha256 が現行のままであることを
確認して併記する（DSL・評価規則・初期センサーの固定確認）。

## 手順3: D/E生成（保持者は関与しない）

コミットメント公開後、あわい側が独立セッションで D/E 各5回
（各エピソード1回、再生成なし）を生成する。保持者はこの間、
params/seeds/salt を誰にも渡さない。生成ペイロードと候補ASTは
sha256 で固定され issue #5 に記録される。

## 手順4: 開示と照合

候補ASTのハッシュ固定が issue #5 で確認できたら、保持者は
params / eval_seeds / salt を開示する（issue #5 コメント可。
この時点で公開してよい）。採点側が
`commitment.verify_commitment(c, params, eval_seeds, salt)` で
照合し、一致した場合のみ採点に進む。不一致なら採点せず、
不一致の事実を記録して手順1からやり直すか本人の判断を仰ぐ。

## 手順5: 採点と独立検証

- 採点: 長4800、評価シード30（各エピソード6）、params を
  envgen に適用して A/B/C/D/E を評価。主評価は D−E 未知再現率差
  （PREREG.md / issue #5 の事前登録どおり）。
- 開示内容と採点結果を公開repoに残し、再現可能にする。
- Codex が独立検証（再現性・漏洩・集計）を行う。保持者は
  検証に必要な開示済み情報以外の追加秘匿情報を持ち込まない。

## 禁止事項

- コミットメント公開前に params/seeds/salt を他席へ渡すこと
- 候補を見てから params/seeds を変更すること
- D/E生成セッションへの参加・助言
- 採点結果を見てからの再開示・値の差し替え
