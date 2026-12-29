---
op: rs_estimate_motion
dim: calib
category: rolling_shutter
in: image2d × image2d
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# rs_estimate_motion — CALIB `rolling_shutter` op

- **データ種**: `image2d × image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.rs_estimate_motion(image_a, image_b, frame_interval_s, line_time_s, *, model='translation', block_px=32, reference_row=None, read_from='top', moving=None)` (実装を直接呼ぶなら `import rollingshutter; rollingshutter.rs_estimate_motion(image_a, image_b, frame_interval_s, line_time_s, *, model='translation', block_px=32, reference_row=None, read_from='top', moving=None)`、台帳から引くなら `opscalib.get("rs_estimate_motion")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure the speed of a scene from two rolling-shutter pictures, with its standard deviation.

The pictures are *frame_interval_s* apart and the motion is taken as constant. Returns a dict with ``motion``
(for :func:`rs_correct` of *image_a*), ``residual_px`` (RMS of all blocks' misfit),
``blocks`` (number matched), ``blocks_left_out`` (of these, far from the rest and not in the fit),
``blocks_skipped``, ``other_motions`` (speeds the pictures fit nearly as well, as with a repeating pattern: which
one is true cannot be told from the two pictures), ``blocks_apart`` (patches of blocks with a shift of their own),
``notes``, ``cannot_tell`` (what two pictures never show: a vibration in step with them) and ``checked``.

*model*: ``"translation"`` or ``"translation+rotation"`` (rotation about the image centre). Blocks are matched
by phase correlation and the motion is fitted with the time at which each row was read, over and over with
the second picture resampled along the motion found, the last passes from the slopes of the picture. In colour
pictures each block is matched in one mix of the channels: where its edges are strongest, or, if that shows stripes
only, in the two strongest colour directions together (a colour with less than a tenth of the contrast is not used).
The estimator recovered turns around 20 degrees in a synthetic benchmark. Larger turns can succeed or be refused,
depending on the images. 合成画像の試験では約 20 度の回転を推定できた。それ以上では画像によって成功する場合と拒否される場合がある。
The motion carries a standard deviation
(``velocity_sd_px_s``, ``omega_sd_deg_s``) from the scatter of the blocks; :func:`rs_correct` turns it into
``position_error_px``. It covers the scatter of the blocks kept, not a wrong *line_time_s* or a motion of another kind.

*moving* (bool (H, W), True on the part in *image_a*): only blocks fully on the part are used. Give it when a
part moves in front of a background that stands still; take *block_px* well below the part's size. *read_from*
and *reference_row* as in :func:`rs_correct`. NaN marks pixels that were not read; blocks with NaN are not used.

Refused: fewer than 6 blocks that fix a shift (blank or striped blocks, structure tensor ratio below 0.05, and
blocks without a clear peak do not), and blocks that agree on no motion (noise alone). Noted: half or more
skipped, a repeating pattern (it can match a period off in every block alike), blocks that stand still while
others move, neighbouring blocks that share another motion, a misfit that goes up and down with the row, and a
misfit above 0.5 px.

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

[rs_distort](rs_distort.md) · [rs_correct](rs_correct.md) · [rs_estimate_from_line](rs_estimate_from_line.md)

---
*Provenance: rollingshutter.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
