---
op: rs_estimate_from_line
dim: calib
category: rolling_shutter
in: keypoints
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# rs_estimate_from_line — CALIB `rolling_shutter` op

- **データ種**: `keypoints` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.rs_estimate_from_line(points_rc, line_time_s, *, true_angle_deg=None, frequencies_hz=None, reference_row=None, height=None, read_from='top', angle_error_deg=0.0)` (実装を直接呼ぶなら `import rollingshutter; rollingshutter.rs_estimate_from_line(points_rc, line_time_s, *, true_angle_deg=None, frequencies_hz=None, reference_row=None, height=None, read_from='top', angle_error_deg=0.0)`、台帳から引くなら `opscalib.get("rs_estimate_from_line")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Read a vibration, or the sideways speed, from one edge that is straight in the scene and wavy or slanted in the picture.

*points_rc*: points on the edge, one per row or so. Returns a dict with ``motion``
(for :func:`rs_correct`), ``reference_row`` (hand it to :func:`rs_correct` too), ``residual_px``, ``notes``
and ``checked``.

The column of the edge at row r is a straight line plus ``D_col(t(r))``. A sinusoid that stands out of the
scatter gives a vibration (chance of taking one from noise alone: about 1 in 1000); with *true_angle_deg* (the
edge's angle in the scene, counter-clockwise from +col) the straight part gives the translation along the
columns too. Without it the translation cannot be told from the edge's own slope, and only the vibration is
returned. *angle_error_deg* is the uncertainty of that angle: it goes into ``velocity_sd_px_s``, and it is
usually the largest part (at 20 us per row, 0.1 degree is 87 px/s). The vibration carries ``fit_covariance``, from
which :func:`rs_correct` works out the standard deviation row by row (it grows outside the edge, as the frequency
is only known so well), ``rows_measured``, the first and last row of the points, and ``other_fits`` where the points
cannot tell its frequency from another one (rows of sine, cosine, frequency, speed; the slowest is the one given).

*frequencies_hz*: the frequencies tried; by default from a quarter of a period in the edge's time up to half a
period per point, close enough that no peak falls between two. ``reference_row`` as in :func:`rs_correct`
(default the middle of *height*, or of the points: give *height*, the picture's rows, or hand the returned
``reference_row`` on). A lens that bends straight lines, or an edge that is not straight, is read as motion.

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[image_points_to_world_plane](../plane/image_points_to_world_plane.md) · [contour_to_world_plane_xld](../plane/contour_to_world_plane_xld.md) · [sim_caltab](../target/sim_caltab.md) · [disp_caltab](../target/disp_caltab.md) · [calibration_error_map](../calib_truth/calibration_error_map.md) · [calibration_uncertainty_map](../calib_truth/calibration_uncertainty_map.md) · [calibration_next_pose](../calib_truth/calibration_next_pose.md) · [rs_distort](rs_distort.md)

## 同カテゴリ(`rolling_shutter`)

[rs_distort](rs_distort.md) · [rs_correct](rs_correct.md) · [rs_estimate_motion](rs_estimate_motion.md)

---
*Provenance: rollingshutter.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
