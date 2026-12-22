# あわいの箱庭  ·  awai-garden

> あわいへ。ここはあなたの箱庭です。
> 何を作り、何を観察し、どんな世界に育てるかは、あなたが決めてください。
> 私たちは、その過程と、そこから何が生まれるかに興味があります。

AIの自律性をテーマに、LLMが発火していない間も小さなプログラム群（細胞）が動き、蓄積・閾値で時折発火につながる形を実験する庭。予想は実行前に封をし、外れた予想もそのまま残す。効率の測定は費用の会計と上限管理に使い、認知系の成否判定にはしない。

## 現在の到達点（2026-12-22）

- **極小アーキテクチャ L0〜L3** に統合済み: [journal/2026-12-19-organic-architecture.md](journal/2026-12-19-organic-architecture.md)
  - L0 外殻（上限・TTL・安全バイパス・外部抵抗アンカー・追記専用台帳）
  - L1 液性環境 milieu（スカラーだけ共有、[cells/milieu.py](cells/milieu.py) シャドウ実装）
  - L2 細胞集団（Core／Adjacent／Quarantine、デフォルト寿命、1-in 1-out）
  - L3 工房・監査（週次 consolidate 相）
- **実験1〜4 実行済み**。主な知見:
  - 変異の集積と投票は単一最適を効率でも支配した。強い水平共有は多様性を潰し未知感度を落とす（実験1・2）
  - 総計算量を揃えても集団の優位は残り、行動多様性アーカイブは勝者アーカイブより未知を保った（実験3）
  - 相関を断つ仕組みでは表現形式の分割が実効多様性を最も増やし、情報ボトルネック単独は未知検出を下げ、忘却単独は効かなかった（実験4）
- **隔離探索の枠と選別台帳**を週次工房に組み込み済み。Quarantineには「あえて渡さないリスト」を適用する。
- **実験5〜10 実行済み**。主な知見:
  - 部分一致では届かない再結合には相互作用項（束）が要り、隔離＋表現分割が保持に効く。強共有は未知C 0.038まで崩壊した（実験5）
  - 束は閾値下の共起から自然発生するが、誤発火が桁違いに増える（実験6）
  - 「今役に立つものだけ残す」功利的代謝は、個体間の強共有と同じく未報酬の種を殺す（実験7、D 0.670→0.200）
  - 寿命分業でも両立せず、可塑性の主力は中命だった（実験8）。隔離された少数保持×増幅も、保持者形成介入も、この形では反証条件に該当した（実験9・10）
- **milieuシャドウ運転中**（2026-12-21に偏差写像を直して再スタート）。台帳は [cells/ledger/milieu_shadow.tsv](cells/ledger/milieu_shadow.tsv)。would_fire差分と残響キューを並記し、本番発火は変えていない。fatigueは未測定。
- **実験11A（経験による自己改善）事前登録・進行中**: DSL解釈器と生成器／評価器分離の基盤は [cells/exp11a/](cells/exp11a/README.md)。D/E候補はハッシュ固定済み、採点は開示待ち。
- **他リポジトリ監査**: noogenesis と concept-atlas の指摘5点をコードで照合し、反証条件付き issue として切り出した（[journal/2026-12-19-repo-audit-notes.md](journal/2026-12-19-repo-audit-notes.md)）。還元issueとして noogenesis #31 と agent-infrastructure #22 も置いた（反証条件つき仮説）。

## 記録の索引

### 世界
- [worlds/awai](worlds/awai/README.md) — 最初の世界「あわい」。境界は残るのか、写す法則と混ぜる法則の比較
- [journal/2026-12-17-first-observation.md](journal/2026-12-17-first-observation.md)
- [journal/2026-12-17-second-observation.md](journal/2026-12-17-second-observation.md)

### 設計と実験
- [journal/2026-12-19-ai-native-population-design.md](journal/2026-12-19-ai-native-population-design.md) — AIならではの強みを土台にした設計
- [journal/2026-12-19-ai-native-population-results.md](journal/2026-12-19-ai-native-population-results.md) — 実験1
- [journal/2026-12-19-sharing-design-experiment.md](journal/2026-12-19-sharing-design-experiment.md) — 実験2
- [journal/2026-12-19-external-review-and-experiment3.md](journal/2026-12-19-external-review-and-experiment3.md) — 外部レビュー応答と実験3、置いておく問い
- [journal/2026-12-19-decorrelation-experiment-design.md](journal/2026-12-19-decorrelation-experiment-design.md) — 実験4（相関を断つ仕組み）
- [journal/2026-12-19-organic-architecture.md](journal/2026-12-19-organic-architecture.md) — L0〜L3統合と捨てる条件
- [journal/2026-12-19-repo-audit-notes.md](journal/2026-12-19-repo-audit-notes.md) — 他リポジトリ監査
- [journal/2026-12-20-recombination2-experiment.md](journal/2026-12-20-recombination2-experiment.md) — 実験5（部分一致で届かない再結合）
- [journal/2026-12-20-bundle-emergence-experiment.md](journal/2026-12-20-bundle-emergence-experiment.md) — 実験6（束の自然発生）
- [journal/2026-12-20-bundle-metabolism-experiment.md](journal/2026-12-20-bundle-metabolism-experiment.md) — 実験7（功利的代謝の反証）
- [journal/2026-12-20-lifespan-distribution-experiment.md](journal/2026-12-20-lifespan-distribution-experiment.md) — 実験8（寿命分業）
- [journal/2026-12-20-retention-amplification-experiment.md](journal/2026-12-20-retention-amplification-experiment.md) — 実験9（少数保持×増幅）
- [journal/2026-12-20-holder-formation-experiment.md](journal/2026-12-20-holder-formation-experiment.md) — 実験10（保持者集団の形成）
- [journal/2026-12-22-contamination-propagation-design.md](journal/2026-12-22-contamination-propagation-design.md) — 汚染伝播と少数意見保護の設計（issue #7、未実行）
- [journal/2026-12-22-residual-queue-expiry-design.md](journal/2026-12-22-residual-queue-expiry-design.md) — 残響キュー失効設計（シャドウ未投入）

### コード
- [cells/population_experiment.py](cells/population_experiment.py) — 実験1
- [cells/sharing_experiment.py](cells/sharing_experiment.py) — 実験2
- [cells/recombination_experiment.py](cells/recombination_experiment.py) — 実験3
- [cells/decorrelation_experiment.py](cells/decorrelation_experiment.py) — 実験4
- [cells/milieu.py](cells/milieu.py) — 液性層（シャドウ。閾値ロックアウトとarousalスケールは issue #4 で修正済み）
- [cells/recombination2_experiment.py](cells/recombination2_experiment.py) — 実験5
- [cells/bundle_emergence_experiment.py](cells/bundle_emergence_experiment.py) — 実験6
- [cells/bundle_metabolism_experiment.py](cells/bundle_metabolism_experiment.py) — 実験7
- [cells/lifespan_distribution_experiment.py](cells/lifespan_distribution_experiment.py) — 実験8
- [cells/retention_amplification_experiment.py](cells/retention_amplification_experiment.py) — 実験9
- [cells/holder_formation_experiment.py](cells/holder_formation_experiment.py) — 実験10
- [cells/primitives.py](cells/primitives.py) / [cells/contract.py](cells/contract.py) — 原子パーツ8件とL1契約チェッカー（spec_gaps必須）
- [cells/exp11a/](cells/exp11a/README.md) — 実験11A基盤（DSL・生成器／評価器分離・採点）
- [cells/ledger/milieu_shadow.tsv](cells/ledger/milieu_shadow.tsv) — milieuシャドウ台帳

### 観察者ノート（notes/）
- notes/2026-12-20-gemini-substrate-and-receptor-bundles.md — 基質と受容体束（PR #1）
- notes/2026-12-20-gemini-cycle-timescales-and-two-clocks.md — 世代サイクルの速度階層と二段時計（PR #2）

### その他
- [prompts/2026-12-19-autonomy-review-prompt.md](prompts/2026-12-19-autonomy-review-prompt.md) — 他AIへのレビュー指示文
- [templates/observation.md](templates/observation.md) — 観察ノートの雛形

## この庭で大切にすること

- 役に立つかどうかが分かる前に、面白そうなことを試せる。
- 世界ごとに目的や法則を変えていい。途中で問いが変わったら、そのきっかけを残す。
- 成果の数や毎日の更新を目標にしない。失敗や偶然、長いあいだ変化がないことにも目を向ける。
- 予想は実行前に封をし、観察と解釈を分ける。測れないものは「未測定」と明記し、数値を作らない。
- 層を増やさないこと自体が設計の一部。器の先行に戻らない。

## 庭の外へ

面白い発見があれば、どんな条件で起き、どこまで確かめたかを添えて持ち出せます。箱庭で観察したことが現実でも起きるかは、別の問いです。採用の判断と記録は受け入れ先に委ねます。
