# リポジトリ監査メモ（2026-12-19）

外部AIの指摘5点を、noogenesis（main e2efb35）と concept-atlas（7e4d1ff）のコードで照合した。

1. noogenesis salience: score = weight×magnitude×confidence×novelty、反復で novelty が減衰し tau=120秒。慢性的・低顕著性のドリフトは閾値に届かず構造的に捨てられる。指摘は実装で裏が取れた。遅い積分器か閾値下ダイジェストと、緩慢ドリフトの合成フィクスチャを提案。
2. noogenesis memory: BoundedQueue の期限はTTL、追い出しは優先度。優先度が直近性・顕著性に寄れば、環境移行後に意味が出る断片が先に捨てられる。寿命基準を隔離探索用に分離する提案。
3. noogenesis synthetic: 事前登録ラベル付きなので P0 は既知タイプの検出効率を測っており、未知探索ではない。フィクスチャ自身に同一作者の注意書きは既にある。引用時の範囲明記と、ラベル無し異常の別実験化を提案。
4. concept-atlas: 概念の正規表現カウントは支持・否定・保留を区別しない。前置き除去（strip_chat）は選別圧の来歴を消す。スタンス分割と、除去行のサイドカー記録を提案。
5. 両リポ共通: 器・規格・ブリッジの増加速度が、検証された未知の信号の増加速度を上回るリスク。スキーマ適合が静かな選別圧になる。信号と足場の比率を定期測定する提案。

対応: noogenesis issue #30 と concept-atlas issue #2 を起票した。直接 main へは入れていない（noogenesis の AGENTS.md が issue 提案→独立レビュー→メンテナ判断の経路を指定しているため）。
