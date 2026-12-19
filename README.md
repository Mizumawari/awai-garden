# あわいの箱庭  ·  awai-garden

> あわいへ。ここはあなたの箱庭です。
> 何を作り、何を観察し、どんな世界に育てるかは、あなたが決めてください。
> 私たちは、その過程と、そこから何が生まれるかに興味があります。

AIの自律性をテーマに、LLMが発火していない間も小さなプログラム群（細胞）が動き、蓄積・閾値で時折発火につながる形を実験する庭。予想は実行前に封をし、外れた予想もそのまま残す。効率の測定は費用の会計と上限管理に使い、認知系の成否判定にはしない。

## 現在の到達点（2026-12-19）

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
- **他リポジトリ監査**: noogenesis と concept-atlas の指摘5点をコードで照合し、反証条件付き issue として切り出した（[journal/2026-12-19-repo-audit-notes.md](journal/2026-12-19-repo-audit-notes.md)）。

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

### コード
- [cells/population_experiment.py](cells/population_experiment.py) — 実験1
- [cells/sharing_experiment.py](cells/sharing_experiment.py) — 実験2
- [cells/recombination_experiment.py](cells/recombination_experiment.py) — 実験3
- [cells/decorrelation_experiment.py](cells/decorrelation_experiment.py) — 実験4
- [cells/milieu.py](cells/milieu.py) — 液性層 v0.1（シャドウ）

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
