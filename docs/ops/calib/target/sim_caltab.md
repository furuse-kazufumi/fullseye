---
op: sim_caltab
dim: calib
category: target
in: table
out: table
halcon: sim_caltab
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# sim_caltab — CALIB `target` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.sim_caltab(caltab, cam_par, pose, image_size=256, mark_radius=3.0)` (実装を直接呼ぶなら `import caltab; caltab.sim_caltab(caltab, cam_par, pose, image_size=256, mark_radius=3.0)`、台帳から引くなら `opscalib.get("sim_caltab")`)
- **HALCON 相当**: `sim_caltab`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

校正板を指定カメラ姿勢で投影した画像をシミュレート(sim_caltab)。

world = (x, y, 0) with (y, x) = ``caltab["points"]`` そのまま(中心化しない)。

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[image_points_to_world_plane](../plane/image_points_to_world_plane.md) · [contour_to_world_plane_xld](../plane/contour_to_world_plane_xld.md) · [disp_caltab](disp_caltab.md) · [calibration_error_map](../calib_truth/calibration_error_map.md) · [calibration_uncertainty_map](../calib_truth/calibration_uncertainty_map.md) · [calibration_next_pose](../calib_truth/calibration_next_pose.md) · [rs_distort](../rolling_shutter/rs_distort.md) · [rs_correct](../rolling_shutter/rs_correct.md)

## 同カテゴリ(`target`)

[caltab_points](caltab_points.md) · [create_caltab](create_caltab.md) · [gen_caltab](gen_caltab.md) · [disp_caltab](disp_caltab.md) · [find_caltab](find_caltab.md)

---
*Provenance: caltab.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
