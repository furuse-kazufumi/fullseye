---
op: graph_components
dim: conngraph
category: stats
in: conn_graph
out: labels
gpu: なし
examples: [gallery_conngraph_closed_forms, poc_bga_ball_type_roundtrip, type_connectivity_tour]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# graph_components — CONNGRAPH `stats` op

- **データ種**: `conn_graph` → `labels`
- **呼び出し**: `import fullseye as fs; fs.ledger.graph_components(W: 'Any') -> 'np.ndarray'` (実装を直接呼ぶなら `import conngraph; conngraph.graph_components(W: 'Any') -> 'np.ndarray'`、台帳から引くなら `opsconngraph.get("graph_components")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

弱連結成分のラベル(0 始まり、ノード番号順の初出で番号づけ)。長さ n の int64。

## 詳しい使い方ガイド

- [conngraph ファミリ ガイド](../guides/conngraph.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery_conngraph_closed_forms](../../../../examples/gallery_conngraph_closed_forms.py) — `py -3.11 examples/gallery_conngraph_closed_forms.py`
- [poc_bga_ball_type_roundtrip](../../../../examples/poc_bga_ball_type_roundtrip.py) — `py -3.11 examples/poc_bga_ball_type_roundtrip.py`
- [type_connectivity_tour](../../../../examples/type_connectivity_tour.py) — `py -3.11 examples/type_connectivity_tour.py`

## 型が繋がる次の op(`labels` を入力に取れる)

[graph_modularity](graph_modularity.md) · [graph_activity_spread](../activity/graph_activity_spread.md) · [graph_block_shuffle](../dimension/graph_block_shuffle.md) · [graph_layer_propagate](../dimension/graph_layer_propagate.md) · [states_layer_dimension](../dimension/states_layer_dimension.md)

## 同カテゴリ(`stats`)

[graph_degree_table](graph_degree_table.md) · [graph_clustering_coefficient](graph_clustering_coefficient.md) · [graph_betweenness](graph_betweenness.md) · [graph_laplacian_spectrum](graph_laplacian_spectrum.md) · [graph_spectral_radius](graph_spectral_radius.md) · [graph_modularity](graph_modularity.md) · [graph_rich_club](graph_rich_club.md) · [graph_motif_count](graph_motif_count.md)

---
*Provenance: conngraph.py — CONNGRAPH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
