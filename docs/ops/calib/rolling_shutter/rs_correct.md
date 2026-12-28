---
op: rs_correct
dim: calib
category: rolling_shutter
in: image2d × table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# rs_correct — CALIB `rolling_shutter` op

- **データ種**: `image2d × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.rs_correct(image, motion, line_time_s, *, reference_row=None, depth=None, depth_ref=None, depth_tolerance_px=0.5, read_from='top', motion_error=0.0, line_time_error=0.0, moving=None)` (実装を直接呼ぶなら `import rollingshutter; rollingshutter.rs_correct(image, motion, line_time_s, *, reference_row=None, depth=None, depth_ref=None, depth_tolerance_px=0.5, read_from='top', motion_error=0.0, line_time_error=0.0, moving=None)`、台帳から引くなら `opscalib.get("rs_correct")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Take the distortion of a rolling shutter out of a picture of a moving part, and say how far off a wrong speed would leave it.

``image``: the picture as read, row r at ``(r - reference_row) * line_time_s`` for ``top`` or
``(reference_row - r) * line_time_s`` for ``bottom``. ``read_from`` は入力配列での読み出し順を指定する。
``depth`` (optional, in the picture's own pixels): translation and vibration scale with ``depth_ref / depth``.
*read_from*: ``"top"`` or ``"bottom"``, the row read first (``"bottom"``: a camera mounted upside down whose
picture was turned back). A sensor turned by 90 degrees reads columns: turn the picture first.
*moving* (optional, bool (H, W), the picture's own pixels): True on what moves, for a part passing in front of
a background that stands still. The part is moved back, the rest stays where it is, and what the part hid is
``flags`` 1, as is a place where a part that touches the border of the picture may belong but was outside. How far a
part reaches beyond the border cannot be told from one picture, so background there is given up with it (some 200
pixels for a part 36 rows high that moved by up to 28 px) and the notes count it. Without it everything is moved alike, and a background that stood still comes out sheared.
A wrong speed or a wrong line time cannot be seen in one picture, so the result always says what it would
cost: ``error_per_percent_px`` has the largest shift left by 1 % of error in the motion (speed, turn rate,
amplitude) and by 1 % in the line time. Give the uncertainties as shares (``motion_error=0.05`` is 5 %,
``line_time_error`` alike) and ``position_error_px`` is the shift per pixel they leave (both together as the
root of the sum of squares, with the standard deviations that the estimates write into the motion). It covers
these errors only, not a motion of another kind.
Returns ``image`` (the picture as if taken all at once at the reference row's time; NaN where flags is 1),
``flags`` (0 corrected, 1 not seen, 2 depends on depth, see the module), ``row_read`` (the row each pixel came
from), ``displacement_px`` (row, col: how far each pixel was moved back), ``error_per_percent_px``,
``position_error_px`` ((H, W), or None when no uncertainty was given), ``notes`` and ``checked``.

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

[rs_distort](rs_distort.md) · [rs_estimate_motion](rs_estimate_motion.md) · [rs_estimate_from_line](rs_estimate_from_line.md)

---
*Provenance: rollingshutter.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
