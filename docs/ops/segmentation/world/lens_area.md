---
op: lens_area
dim: segmentation
category: world
in: 
out: scalar
gpu: なし
examples: [gallery_seg_measures]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# lens_area — SEGMENTATION `world` op

- **データ種**: `なし` → `scalar`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.lens_area(r: 'float', d: 'float') -> 'float'` (実装を直接呼ぶなら `import segworld; segworld.lens_area(r: 'float', d: 'float') -> 'float'`、台帳から引くなら `opssegmentation.get("lens_area")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

等しい半径 r の 2 円(中心間 d)の重なりの面積(閉形式)。d ≥ 2r なら 0。

面積の単位は入力長さの単位の二乗。 Area is in squared input length units.

## 詳しい使い方ガイド

- [halcon_segmentation ファミリ ガイド](../guides/halcon_segmentation.md)

## 背景知識ガイド(この op の手前にある物理・規約)

- [segmentation_scoring_and_worlds](../guides/segmentation_scoring_and_worlds.md) — 分割の採点と真値つき合成世界 — どの物差しがどの壊れ方に盲目か

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery_seg_measures](../../../../examples/gallery_seg_measures.py) — `py -3.11 examples/gallery_seg_measures.py`

## 型が繋がる次の op(`scalar` を入力に取れる)

—

## 同カテゴリ(`world`)

[world_blobs_touching](world_blobs_touching.md) · [world_grains_voronoi](world_grains_voronoi.md) · [world_parts_with_shadow](world_parts_with_shadow.md) · [world_texture_regions](world_texture_regions.md) · [world_gradient_illumination](world_gradient_illumination.md) · [world_thin_structures](world_thin_structures.md) · [voronoi_cells](voronoi_cells.md)

---
*Provenance: segworld.py — SEGMENTATION operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
