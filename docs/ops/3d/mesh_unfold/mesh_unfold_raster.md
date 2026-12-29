---
op: mesh_unfold_raster
dim: 3d
category: mesh_unfold
in: table
out: table
gpu: なし
examples: [unfold_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# mesh_unfold_raster — 3D `mesh_unfold` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_unfold_raster(flat, mm_per_px, *, values=None, values_per='auto', side='front', fill=0.0) -> 'dict'` (実装を直接呼ぶなら `import meshunfold; meshunfold.mesh_unfold_raster(flat, mm_per_px, *, values=None, values_per='auto', side='front', fill=0.0) -> 'dict'`、台帳から引くなら `ops3d.get("mesh_unfold_raster")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平らに広げた面を絵にし、画素ごとに部品の上の場所と本当の面積を付けて返す(2-D の検査に渡す)。

The flat as a picture, with the place on the part and the real area behind every pixel -> dict.

``flat``: the result of ``mesh_unfold``. ``values``: what to show, per vertex (n,) or (n, 3) (height, deviation, colour), or per face
(m,) or (m, 3); ``values_per`` = ``"vertex"`` or ``"face"`` says which, and is needed when the mesh has as many of one as of the other
(``"auto"`` takes them per vertex then, with a note). ``side``: ``"front"`` is the view from the side the normals point to, so that
print reads the right way; ``"back"`` the view from the other side. ``fill``: the grey value outside.

Returns ``image`` (H, W) or (H, W, 3) (None without ``values``), ``mask`` (the part covers the pixel, or some of it at the edge),
``points`` (H, W, 3) and ``normals`` on the part (of the middle of the pixel, or of the nearest covered place; NaN outside), ``face``
(-1 outside), ``px_area_mm2`` (the area on the part of what the pixel covers, all sheets of it where the flat lies on itself, 0
outside: add it up over a region for its real area), ``stretch_max``, ``overlap`` (the pixel stands for several places), ``x_mm`` per
column and ``y_mm`` per row (the first row is the top), ``mm_per_px``, ``side`` and ``notes``. The dict is the ``grid`` of
``mesh_unfold_to_3d``, ``mesh_unfold_to_flat`` and ``mesh_unfold_length``.

To put photos on it: ``view_carry_to_points([(camera, photo, depth)], pic["points"][pic["mask"]], normals=pic["normals"][pic["mask"]])``
gives the colour of each pixel and leaves out hidden places.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [unfold_inspect](../../../../examples_3d/unfold_inspect.py) — `py -3.11 examples_3d/unfold_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`mesh_unfold`)

[mesh_cut_open](mesh_cut_open.md) · [mesh_unfold](mesh_unfold.md) · [mesh_unfold_to_3d](mesh_unfold_to_3d.md) · [mesh_unfold_to_flat](mesh_unfold_to_flat.md) · [mesh_unfold_length](mesh_unfold_length.md)

---
*Provenance: meshunfold.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
