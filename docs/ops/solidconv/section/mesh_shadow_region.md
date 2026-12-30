---
op: mesh_shadow_region
dim: solidconv
category: section
in: mesh × table × scalar
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# mesh_shadow_region — SOLIDCONV `section` op

- **データ種**: `mesh × table × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_shadow_region(mesh, frame, cell=None, *, grid=None) -> 'dict'` (実装を直接呼ぶなら `import solidconv; solidconv.mesh_shadow_region(mesh, frame, cell=None, *, grid=None) -> 'dict'`、台帳から引くなら `opssolidconv.get("mesh_shadow_region")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

メッシュを平面へまっすぐ写した影を、領域の画像にする(平行な光、面の向きは問わない)。

光は平面の法線に沿う。別の向きの影は、その向きを法線にした ``frame`` を渡す。``cell``・``grid`` と画素の決まりは
:func:`planeconv.plane_polygon_to_region` と同じ: 画素の**中心**が影の中にある画素を採る。閉じていないメッシュでもよい。

返り値: ``region`` (H,W) bool・``grid``・``area``・``n_outside``(画像の外へはみ出した三角形の数)。輪郭が要る時は
:func:`planeconv.plane_region_to_polygon` へ。カメラから見た(遠近のある)影は ``view_render`` の ``object_id`` か
``render_mesh`` の ``silhouette``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mesh_extrude_polygon](../solid/mesh_extrude_polygon.md) · [mesh_revolve_polygon](../solid/mesh_revolve_polygon.md) · [mesh_from_shape](../solid/mesh_from_shape.md) · [mesh_cut_by_plane](mesh_cut_by_plane.md) · [section_wall_thickness](section_wall_thickness.md) · [section_holes](section_holes.md) · [bent_sheet](bent_sheet.md)

## 同カテゴリ(`section`)

[mesh_cut_by_plane](mesh_cut_by_plane.md) · [section_wall_thickness](section_wall_thickness.md) · [section_holes](section_holes.md) · [bent_sheet](bent_sheet.md)

---
*Provenance: solidconv.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
