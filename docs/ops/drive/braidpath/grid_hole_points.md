---
op: grid_hole_points
dim: drive
category: braidpath
in: image2d
out: matrix
gpu: なし
examples: [poc_braid_homotopy_classes]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# grid_hole_points — DRIVE `braidpath` op

- **データ種**: `image2d` → `matrix`
- **呼び出し**: `import fullseye as fs; fs.ledger.grid_hole_points(grid) -> 'np.ndarray'` (実装を直接呼ぶなら `import braidpath; braidpath.grid_hole_points(grid) -> 'np.ndarray'`、台帳から引くなら `opsdrive.get("grid_hole_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

格子の穴(外周に触れない、塞がったマスの連結成分)ごとに代表の点を 1 つ: 重心に最も近い塞がったマスの中心 [x, y]。

外周に触れる塞がりは外の世界とつながっているので穴にならない(経路の類を増やさない)。4 連結(移動と同じ)。

Raises: ValueError(格子が空・2 次元でない・非有限の値を含む —— NaN を「走れる」と読まない)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_braid_homotopy_classes](../../../../examples/poc_braid_homotopy_classes.py) — `py -3.11 examples/poc_braid_homotopy_classes.py`

## 型が繋がる次の op(`matrix` を入力に取れる)

[world_camera](../world/world_camera.md) · [lidar_scan](../lidar/lidar_scan.md) · [relative_motion](../ttc/relative_motion.md) · [foe_from_motion](../ttc/foe_from_motion.md) · [flow_from_depth_motion](../ttc/flow_from_depth_motion.md) · [ttc_truth](../ttc/ttc_truth.md) · [world_materials](../terrain/world_materials.md) · [mesh_signed_volume](../terrain/mesh_signed_volume.md)

## 同カテゴリ(`braidpath`)

[braid_from_trajectories](braid_from_trajectories.md) · [braid_reduce](braid_reduce.md) · [braid_artin_images](braid_artin_images.md) · [dynnikov_coordinates](dynnikov_coordinates.md) · [dynnikov_act](dynnikov_act.md) · [braid_equivalent](braid_equivalent.md) · [homotopy_class_compare](homotopy_class_compare.md) · [pairwise_winding](pairwise_winding.md)

---
*Provenance: braidpath.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
