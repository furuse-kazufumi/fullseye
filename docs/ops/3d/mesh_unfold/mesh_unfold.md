---
op: mesh_unfold
dim: 3d
category: mesh_unfold
in: mesh
out: table
gpu: なし
examples: [unfold_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# mesh_unfold — 3D `mesh_unfold` op

- **データ種**: `mesh` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_unfold(vertices, faces, *, up=None, noise_mm=None, iters=1000, tol=1e-07) -> 'dict'` (実装を直接呼ぶなら `import meshunfold; meshunfold.mesh_unfold(vertices, faces, *, up=None, noise_mm=None, iters=1000, tol=1e-07) -> 'dict'`、台帳から引くなら `ops3d.get("mesh_unfold")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

曲がった面のメッシュを、伸びをできるだけ少なく平らに広げ、どこがどれだけ伸びたかを返す。

Unfold a curved surface mesh flat with as little stretch as it can, and say where it is stretched -> dict.

``up`` (x, y, z): the direction on the part that points up in the flat, for text and pictures; without it the longest side of the
flat lies along x. The flat is seen from the side the faces' normals point to and is never a mirror image.
``noise_mm``: the scatter of the vertices per axis; without it, it is read off the mesh. ``iters``, ``tol``: the most rounds, and
the change per round (relative to the size of the mesh) at which they stop.

The mesh must be one piece with one outer edge; holes stay open. A tube is refused: pass it through ``mesh_cut_open`` first.

Returns ``uv`` (n, 2) in the unit of the vertices (NaN for a vertex without a face), ``vertices``, ``faces``, and per face
``stretch_max``, ``stretch_min`` (the largest and smallest change of length in any direction, flat over real, 1 = none), ``area_ratio``
(flat over real), ``angle_distortion``, ``flipped`` (turned over), ``overlap`` (lies on another part of the flat). ``summary`` holds
the largest values, ``stretch_99`` (99 % of the area is changed in length by less than this part),
``flipped_share``, ``overlap_share`` (parts of the area), ``holes``, ``noise_mm`` and
the two errors the flat of a mesh can not show: ``chord_shortening`` (where the surface turns by ``t`` across one triangle, the mesh
is ``t^2 / 24`` shorter than the smooth surface) and ``noise_lengthening`` (noise makes the surface longer by about ``2 noise^2 /
edge^2``; both None when the mesh is too small or narrow to read the scatter off it). ``ok`` is False when more than 0.01 % of the area
(counted in whole faces) is folded or lies on another part, so that a pixel of the flat stands for two places, or when the rounds did not settle. ``notes``
says all this in words.

A flat with stretch still measures right: ``mesh_unfold_raster`` gives the real area of each pixel, ``mesh_unfold_length`` the real
length of a path.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [unfold_inspect](../../../../examples_3d/unfold_inspect.py) — `py -3.11 examples_3d/unfold_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`mesh_unfold`)

[mesh_cut_open](mesh_cut_open.md) · [mesh_unfold_raster](mesh_unfold_raster.md) · [mesh_unfold_to_3d](mesh_unfold_to_3d.md) · [mesh_unfold_to_flat](mesh_unfold_to_flat.md) · [mesh_unfold_length](mesh_unfold_length.md)

---
*Provenance: meshunfold.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
