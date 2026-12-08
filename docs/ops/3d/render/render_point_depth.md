---
op: render_point_depth
dim: 3d
category: render
in: points
out: depth
gpu: なし
examples: [sfm_recon]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# render_point_depth — 3D `render` op

- **データ種**: `points` → `depth`
- **呼び出し**: `import fullseye as fs; fs.ledger.render_point_depth(points, K, size, R=None, t=None)` (実装を直接呼ぶなら `import match3d; match3d.render_point_depth(points, K, size, R=None, t=None)`、台帳から引くなら `ops3d.get("render_point_depth")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

点群 → 深度画像(z-buffer、各画素に最近点の深度)。観測合成/外観検査サンプル。

``project_points(points, K, R, t)`` で ``(u, v, z)`` を取り、``round`` した画素 ``(row=v,
col=u)`` が ``size=(H, W)`` 内かつ ``z > 0`` の点だけを、遠い順に書いて近い点で上書きする
(同一画素は最小 z が残る)。点が無い画素は **0**(``tsdf_from_depth`` / ``depth_to_points`` が
無効値として扱う規約)。返り値 ``(H, W)`` float64、単位は点の座標の単位。
- 1 点 = 1 画素なので疎な点群は穴だらけになる(``mesh_to_points`` で密にしてから)。splat
  半径は無い。
- ``K`` は numpy (3,3)、``R``/``t`` は省略可。
後段: ``depth_to_points`` で戻す、``normals_from_depth`` で法線、``tsdf_from_depth``。

空の入力(``points`` が 0 要素)は空を返す(理由: 像の大きさは ``size`` で決まっていて、点の無いフレームは普通にある。全画素が 0(無効)の深度画像が正しい答え)。

## 背景知識ガイド(この op の手前にある物理・規約)

- [blender_interop](../guides/blender_interop.md) — Blender との併用 — 形を作って fullseye で測る(軸・単位・正解データの罠)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [sfm_recon](../../../../examples_3d/sfm_recon.py) — `py -3.11 examples_3d/sfm_recon.py`

## 型が繋がる次の op(`depth` を入力に取れる)

[depth_to_points](../transform/depth_to_points.md) · [tsdf_from_depth](../transform/tsdf_from_depth.md) · [to_points](../transform/to_points.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [depth_to_organized_points](../range_image/depth_to_organized_points.md) · [normals_from_depth](../range_image/normals_from_depth.md) · [occlusion_edges](../range_image/occlusion_edges.md) · [bearing_angle_image](../range_image/bearing_angle_image.md)

## 同カテゴリ(`render`)

[project_points](project_points.md) · [points_render](points_render.md) · [render_volume_projection](render_volume_projection.md) · [render_shaded](render_shaded.md) · [ambient_occlusion](ambient_occlusion.md) · [cast_shadow](cast_shadow.md) · [phong_shade](phong_shade.md) · [matcap_shade](matcap_shade.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
