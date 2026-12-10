---
op: pc_fill_sparse
dim: 3d
category: resolution
in: points
out: points
gpu: なし
examples: [mesh_resolution_demo]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# pc_fill_sparse — 3D `resolution` op

- **データ種**: `points` → `points`
- **呼び出し**: `import fullseye as fs; fs.ledger.pc_fill_sparse(points, spacing, k=8)` (実装を直接呼ぶなら `import meshres; meshres.pc_fill_sparse(points, spacing, k=8)`、台帳から引くなら `ops3d.get("pc_fill_sparse")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Insert points where the local spacing exceeds *spacing*, on the local PCA plane (``points``).

For every point whose distance to its *k*-th neighbour exceeds *spacing*,
the segments to those neighbours longer than *spacing* are subdivided at
*spacing* intervals; the new points are projected onto the plane fitted
(PCA) to the point's neighbourhood so they follow the surface rather than
cut chords across it. The original points are kept; the result is then a
cloud whose spacing is ≤ target almost everywhere (pass it to
:func:`pc_poisson_disk` to remove the duplicates a shared edge creates —
:func:`pc_density_equalize` does both).

## 背景知識ガイド(この op の手前にある物理・規約)

- [depth_sensors](../guides/depth_sensors.md) — 深度センサの知識 — 測距原理・実機の値・欠測の出方

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [mesh_resolution_demo](../../../../examples_3d/mesh_resolution_demo.py) — `py -3.11 examples_3d/mesh_resolution_demo.py`

## 型が繋がる次の op(`points` を入力に取れる)

[points_to_voxel](../transform/points_to_voxel.md) · [gaussians_to_voxel](../transform/gaussians_to_voxel.md) · [estimate_point_normals](../transform/estimate_point_normals.md) · [to_points](../transform/to_points.md) · [match_points_ncc](../match_localize/match_points_ncc.md) · [match_pca](../match_pose/match_pca.md) · [find_surface_pose](../match_pose/find_surface_pose.md) · [ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md)

## 同カテゴリ(`resolution`)

[mesh_edge_stats](mesh_edge_stats.md) · [mesh_detail_map](mesh_detail_map.md) · [mesh_split_long_edges](mesh_split_long_edges.md) · [mesh_isotropic_remesh](mesh_isotropic_remesh.md) · [mesh_sample_points](mesh_sample_points.md) · [mesh_lod_chain](mesh_lod_chain.md) · [mesh_select_lod](mesh_select_lod.md) · [mesh_reduction_report](mesh_reduction_report.md)

---
*Provenance: meshres.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
