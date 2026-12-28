---
op: rs_distort
dim: calib
category: rolling_shutter
in: image2d × table
out: image2d
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# rs_distort — CALIB `rolling_shutter` op

- **データ種**: `image2d × table` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.rs_distort(image, motion, line_time_s, *, reference_row=None, depth=None, depth_ref=None, read_from='top')` (実装を直接呼ぶなら `import rollingshutter; rollingshutter.rs_distort(image, motion, line_time_s, *, reference_row=None, depth=None, depth_ref=None, read_from='top')`、台帳から引くなら `opscalib.get("rs_distort")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Make the picture a rolling-shutter camera would take of a moving scene, to test a correction with.

*image* is the scene taken all at once at t = 0. Returns (H, W[, C]), NaN where nothing was seen. Row r is read at
``(r - reference_row) * line_time_s`` for ``top`` or ``(reference_row - r) * line_time_s`` for ``bottom``
(default reference: the middle row). ``read_from`` は入力配列での読み出し順を指定する。 With *depth*
the translation and vibration of a point scale with ``depth_ref / depth`` (a camera moving past the scene;
default ``depth_ref``: the median depth), the depth being that of the picture taken all at once.
Near points hide far ones, and a gap that opens beside them is NaN. A depth step is a difference more than 4 times
that of the neighbours beside it; nothing is mixed over it. Noise in the depth is taken as shape: 1 % of noise at
7 px of motion put the picture off by up to 0.12 px (99 % of the pixels) and opened 2 false gaps in 10,000 pixels.
*read_from*: ``"top"`` or ``"bottom"``, the row read first (``"bottom"``: a camera mounted upside down whose
picture was turned back).

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`image2d` を入力に取れる)

[find_caltab](../target/find_caltab.md) · [find_marks_and_pose](../calibrate/find_marks_and_pose.md) · [find_checkerboard_corners](../checkerboard/find_checkerboard_corners.md) · [rs_correct](rs_correct.md) · [rs_estimate_motion](rs_estimate_motion.md)

## 同カテゴリ(`rolling_shutter`)

[rs_correct](rs_correct.md) · [rs_estimate_motion](rs_estimate_motion.md) · [rs_estimate_from_line](rs_estimate_from_line.md)

---
*Provenance: rollingshutter.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
