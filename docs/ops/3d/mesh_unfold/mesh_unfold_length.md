---
op: mesh_unfold_length
dim: 3d
category: mesh_unfold
in: table × keypoints
out: table
gpu: なし
examples: [unfold_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# mesh_unfold_length — 3D `mesh_unfold` op

- **データ種**: `table × keypoints` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_unfold_length(flat, path, *, grid=None) -> 'dict'` (実装を直接呼ぶなら `import meshunfold; meshunfold.mesh_unfold_length(flat, path, *, grid=None) -> 'dict'`、台帳から引くなら `ops3d.get("mesh_unfold_length")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平らな絵に引いた線の、部品の上での本当の長さ(傷・割れ・溶接線)を、伸びを除いて返す。

The real length on the part of a path drawn in the flat, with the stretch taken out -> dict.

``flat``: the result of ``mesh_unfold``. ``path`` (k, 2), k >= 2: (x, y) in the flat, or, with ``grid`` (the result of
``mesh_unfold_raster``), (row, col) pixels: the ends of a scratch, the middle line of a crack, a weld seam.

Every stretch of the path is cut where it passes from one triangle to the next, so the length is exact for the mesh. Returns
``length_mm``, ``flat_length_mm``, ``segments_mm`` (per step of the path) and ``outside_mm``: the flat length of the parts that run
outside the flat (over a hole or past the edge); those are not in ``length_mm``, and ``notes`` says so.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [unfold_inspect](../../../../examples_3d/unfold_inspect.py) — `py -3.11 examples_3d/unfold_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`mesh_unfold`)

[mesh_cut_open](mesh_cut_open.md) · [mesh_unfold](mesh_unfold.md) · [mesh_unfold_raster](mesh_unfold_raster.md) · [mesh_unfold_to_3d](mesh_unfold_to_3d.md) · [mesh_unfold_to_flat](mesh_unfold_to_flat.md)

---
*Provenance: meshunfold.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
