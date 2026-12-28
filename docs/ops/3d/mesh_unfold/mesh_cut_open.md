---
op: mesh_cut_open
dim: 3d
category: mesh_unfold
in: mesh
out: mesh
gpu: なし
examples: [unfold_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# mesh_cut_open — 3D `mesh_unfold` op

- **データ種**: `mesh` → `mesh`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_cut_open(vertices, faces, *, near=None, holes=False)` (実装を直接呼ぶなら `import meshunfold; meshunfold.mesh_cut_open(vertices, faces, *, near=None, holes=False)`、台帳から引くなら `ops3d.get("mesh_cut_open")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

筒の形のメッシュ(缶・管・コップ)を縁から縁まで切り開き、平らに広げられる形にする。

Cut a tube open along its edges, from rim to rim, so that it can be unfolded -> (vertices, faces).

For a can, a pipe, a sleeve, a cone without its tip. The cut runs along the shortest way over the mesh's edges, or through the
vertex nearest to ``near`` (x, y, z): put it where nothing is to be inspected. The vertices on the cut are doubled: the rows of
``vertices`` stay where they were and the doubles are added at the end, so values per vertex are carried over by
``values[index]`` with the index of the nearest old vertex, and the faces keep their order.

A branched pipe is cut once per extra rim. Holes are not cut to, unless ``holes=True``: for a wide cone with its tip missing, where the
middle hole keeps the surface from opening. A mesh that already opens flat comes back unchanged. A closed
mesh is refused: it has no rim to start at.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [unfold_inspect](../../../../examples_3d/unfold_inspect.py) — `py -3.11 examples_3d/unfold_inspect.py`

## 型が繋がる次の op(`mesh` を入力に取れる)

[mesh_to_voxel](../transform/mesh_to_voxel.md) · [mesh_to_points](../transform/mesh_to_points.md) · [to_points](../transform/to_points.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [ambient_occlusion](../render/ambient_occlusion.md) · [cast_shadow](../render/cast_shadow.md) · [supersample_mesh](../render/supersample_mesh.md) · [render_beauty](../render/render_beauty.md)

## 同カテゴリ(`mesh_unfold`)

[mesh_unfold](mesh_unfold.md) · [mesh_unfold_raster](mesh_unfold_raster.md) · [mesh_unfold_to_3d](mesh_unfold_to_3d.md) · [mesh_unfold_to_flat](mesh_unfold_to_flat.md) · [mesh_unfold_length](mesh_unfold_length.md)

---
*Provenance: meshunfold.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
