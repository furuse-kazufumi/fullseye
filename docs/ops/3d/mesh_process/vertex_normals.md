---
op: vertex_normals
dim: 3d
category: mesh_process
in: mesh
out: normals
gpu: なし
examples: [mesh_props]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# vertex_normals — 3D `mesh_process` op

- **データ種**: `mesh` → `normals`
- **呼び出し**: `import fullseye as fs; fs.ledger.vertex_normals(mesh, method='exact') -> 'np.ndarray'` (実装を直接呼ぶなら `import mesh_props; mesh_props.vertex_normals(mesh, method='exact') -> 'np.ndarray'`、台帳から引くなら `ops3d.get("vertex_normals")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

三角形メッシュの**頂点法線**(面積重み付きで集約した単位法線)。→ (N,3)。

各三角形の外積ベクトル(=面法線×2·面積)を、その 3 頂点へ散布加算し、頂点ごとに正規化する。
大きい(重要な)面ほど寄与が大きい面積重み付き平均になり、向きは面の巻き順から一貫する。
``normals_orient.estimate_normals``(点群 PCA・符号未定)と違い、追加の向き付け工程は不要。

Args:
    method: ``"exact"`` keeps the historical accumulation order.
        ``"fast"`` uses component-wise ``bincount``; on measured probes
        it differed by at most 3.6e-15 and may differ at vertices whose
        incident face normals nearly cancel.
    mesh: (vertices (N,3), faces (M,3)) のタプル。

Returns:
    (N,3) の単位頂点法線。

Raises:
    ValueError: 形状不正・範囲外 index、または法線が定義できない頂点(入射面が無い/
        寄与が相殺してゼロ)があるとき。

## 背景知識ガイド(この op の手前にある物理・規約)

- [blender_interop](../guides/blender_interop.md) — Blender との併用 — 形を作って fullseye で測る(軸・単位・正解データの罠)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [mesh_props](../../../../examples_3d/mesh_props.py) — `py -3.11 examples_3d/mesh_props.py`

## 型が繋がる次の op(`normals` を入力に取れる)

[icp_point2plane](../refine/icp_point2plane.md) · [compute_fpfh](../feature_register/compute_fpfh.md) · [shot_descriptor](../feature_register/shot_descriptor.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [reflect](../optics/reflect.md) · [refract](../optics/refract.md) · [normal_consistency](../metrics/normal_consistency.md) · [ransac_cylinder](../robust_fit/ransac_cylinder.md)

## 同カテゴリ(`mesh_process`)

[laplacian_smooth](laplacian_smooth.md) · [taubin_smooth](taubin_smooth.md) · [decimate_qem](decimate_qem.md) · [face_normals](face_normals.md) · [mesh_area](mesh_area.md) · [vertex_curvature](vertex_curvature.md) · [face_areas](face_areas.md) · [mesh_volume](mesh_volume.md)

---
*Provenance: mesh_props.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
