---
op: box_sdf
dim: 3d
category: sdf_csg
in: coordgrid
out: sdf
gpu: なし
examples: [gear_metrology, render_beauty, sdf_csg]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# box_sdf — 3D `sdf_csg` op

- **データ種**: `coordgrid` → `sdf`
- **呼び出し**: `import fullseye as fs; fs.ledger.box_sdf(grid, center, half_extents)` (実装を直接呼ぶなら `import sdf_ops; sdf_ops.box_sdf(grid, center, half_extents)`、台帳から引くなら `ops3d.get("box_sdf")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

軸平行直方体の**厳密**な符号付き距離場(内側負・外側正)。

Inigo Quilez の box SDF: ``q = |p-center| - half_extents`` とし、
    ``outside = |max(q,0)|`` (角/辺/面の外はユークリッド距離),
    ``inside  = min(max(q_x,q_y,q_z), 0)`` (内側は最近面までの負値),
    ``sdf = outside + inside``。
``half_extents`` は各軸の**半辺長**(中心から面まで)。外側は厳密距離(角では対角、面前は
垂直距離)、内側も最近面までの厳密負距離を与える。

半辺長が 1 つでも負、または形の不正な grid / center / half_extents は ``ValueError``。

空の入力(``grid`` が 0 要素)は ValueError。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gear_metrology](../../../../examples_3d/gear_metrology.py) — `py -3.11 examples_3d/gear_metrology.py`
- [render_beauty](../../../../examples_3d/render_beauty.py) — `py -3.11 examples_3d/render_beauty.py`
- [sdf_csg](../../../../examples_3d/sdf_csg.py) — `py -3.11 examples_3d/sdf_csg.py`

## 型が繋がる次の op(`sdf` を入力に取れる)

[sdf_to_occupancy](../transform/sdf_to_occupancy.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [integrate](../tsdf_fusion/integrate.md) · [extract_surface_points](../tsdf_fusion/extract_surface_points.md) · [query_distance](../occupancy/query_distance.md) · [sdf_union](sdf_union.md) · [sdf_intersect](sdf_intersect.md) · [sdf_subtract](sdf_subtract.md)

## 同カテゴリ(`sdf_csg`)

[grid_coords](grid_coords.md) · [sphere_sdf](sphere_sdf.md) · [plane_sdf](plane_sdf.md) · [cylinder_sdf](cylinder_sdf.md) · [torus_sdf](torus_sdf.md) · [capsule_sdf](capsule_sdf.md) · [sdf_union](sdf_union.md) · [sdf_intersect](sdf_intersect.md)

---
*Provenance: sdf_ops.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
