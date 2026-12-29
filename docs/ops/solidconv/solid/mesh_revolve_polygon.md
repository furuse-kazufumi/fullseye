---
op: mesh_revolve_polygon
dim: solidconv
category: solid
in: table
out: mesh
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# mesh_revolve_polygon — SOLIDCONV `solid` op

- **データ種**: `table` → `mesh`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_revolve_polygon(polygon, n=64, *, axis_point=(0.0, 0.0, 0.0), axis=(0.0, 0.0, 1.0), angle_deg=360.0)` (実装を直接呼ぶなら `import solidconv; solidconv.mesh_revolve_polygon(polygon, n=64, *, axis_point=(0.0, 0.0, 0.0), axis=(0.0, 0.0, 1.0), angle_deg=360.0)`、台帳から引くなら `opssolidconv.get("mesh_revolve_polygon")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

穴つきの多角形を軸のまわりに回して、閉じたメッシュにする(回転体)。

``polygon`` の x は軸からの距離(0 以上)、y は軸に沿った位置(``axis_point`` が 0、``axis`` の向きが正)。``n``: 1 周を何等分
するか(3 以上)。``angle_deg``: 回す角度(0 より大きく 360 まで)。360 未満なら両端に平らなふたが付き、分割の数は ``n`` に
角度の割合を掛けて切り上げる。角度は ``axis`` の側から見て反時計回り。軸の上の点は 1 点にまとめる。

返り値 ``(V, F)``。閉じている。円を n 角形にするので体積は小さめで、真の値(面積 × 重心の描く円周)の
``sin(t) / t`` 倍(t = 1 等分の角度)。n = 64 で −0.16 %、刻みを半分にすると不足は 1/4。

なめらかな NURBS の断面を回した曲面の点の格子は ``nurbs_revolve``(三角形・穴・ふたは無い)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`mesh` を入力に取れる)

[mesh_cut_by_plane](../section/mesh_cut_by_plane.md) · [mesh_shadow_region](../section/mesh_shadow_region.md)

## 同カテゴリ(`solid`)

[mesh_extrude_polygon](mesh_extrude_polygon.md) · [mesh_from_shape](mesh_from_shape.md)

---
*Provenance: solidconv.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
