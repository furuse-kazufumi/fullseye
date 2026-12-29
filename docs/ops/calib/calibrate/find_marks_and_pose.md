---
op: find_marks_and_pose
dim: calib
category: calibrate
in: image2d
out: table
halcon: find_marks_and_pose
gpu: なし
examples: [poc_caltab_chain_truth]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# find_marks_and_pose — CALIB `calibrate` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.find_marks_and_pose(image, cam_par, caltab, thresh=0.5, max_reproj_rms=3.0)` (実装を直接呼ぶなら `import caltab; caltab.find_marks_and_pose(image, cam_par, caltab, thresh=0.5, max_reproj_rms=3.0)`、台帳から引くなら `opscalib.get("find_marks_and_pose")`)
- **HALCON 相当**: `find_marks_and_pose`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

マーク検出 + 校正板の姿勢推定(平面ホモグラフィ → pose)(find_marks_and_pose)。

対応づけは行優先ソートではなく **ホモグラフィ誘導**: 検出マークと理想格子の 4 隅
(row±col の極値)から初期 H を作り、理想点を投影して最近傍マークを 1 対 1 に
割り当て、全対応で H を再推定。極値で格子が埋まらなければ、凸包の隅を巡回して調べる。
If image extrema do not seed the full grid, check distinct convex-hull corners against the grid.
Symmetric grids are oriented by their sides in the image.

fail-closed: マークが 4 個未満/対応が 4 組未満/再投影 RMS が
``max_reproj_rms`` [px] を超えるときは ``ValueError``(``None`` で無効化可)。
Raises ``ValueError`` for collinear plate points or non-finite and
otherwise undetermined homography correspondences.
戻り値: ``marks`` (M,2) 対応づいた検出マーク(``ideal_index`` の順)、``pose`` 4x4、
``homography`` (x,y)→(col,row)、``reproj_rms`` [px]、``residuals`` (M,)、``n_marks``、
``reproj_margin``(``max_reproj_rms - reproj_rms`` [px]。拒否の線までの余裕で、小さいほど
「かろうじて通った」。``max_reproj_rms=None`` なら ``None``)。
world は ``caltab["points"]`` の (y, x) をそのまま (x, y, 0) とする。
遠い板原点では局所座標で解き、姿勢と H を板座標へ戻す。
Poses and homographies use the supplied board coordinates. The residuals and gate
measure the returned pose, including the rounding of its translation at a distant datum.
再投影誤差には遠い板原点へ戻す際の丸めも含む。

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_caltab_chain_truth](../../../../examples/poc_caltab_chain_truth.py) — `py -3.11 examples/poc_caltab_chain_truth.py`

## 型が繋がる次の op(`table` を入力に取れる)

[image_points_to_world_plane](../plane/image_points_to_world_plane.md) · [contour_to_world_plane_xld](../plane/contour_to_world_plane_xld.md) · [sim_caltab](../target/sim_caltab.md) · [disp_caltab](../target/disp_caltab.md) · [calibration_error_map](../calib_truth/calibration_error_map.md) · [calibration_uncertainty_map](../calib_truth/calibration_uncertainty_map.md) · [calibration_next_pose](../calib_truth/calibration_next_pose.md) · [rs_distort](../rolling_shutter/rs_distort.md)

## 同カテゴリ(`calibrate`)

[camera_calibration](camera_calibration.md) · [hand_eye_calibration](hand_eye_calibration.md) · [camera_calibration_lm](camera_calibration_lm.md) · [stereo_calibration_lm](stereo_calibration_lm.md)

---
*Provenance: caltab.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
