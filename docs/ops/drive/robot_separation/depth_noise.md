---
op: depth_noise
dim: drive
category: robot_separation
in: any
out: table
gpu: なし
examples: [robot_cell_separation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# depth_noise — DRIVE `robot_separation` op

- **データ種**: `any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.depth_noise(frames, *, max_range_mm=None)` (実装を直接呼ぶなら `import separation; separation.depth_noise(frames, *, max_range_mm=None)`、台帳から引くなら `opsdrive.get("depth_noise")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure depth noise from repeated pictures of a scene that does not move, such as a wall. Take about 100.
動かない場面(壁など)を繰り返し撮った画像から深度の雑音を測る。100 コマほど撮る。

frames has the shape (pictures, height, width) in mm. 0, NaN and max_range_mm or more are missing. Returns
sd_mm per pixel (NaN where fewer than half of the pictures have a value), median_sd_mm, noise_correlation_px and
pixels. The width is the square root of the summed correlation between a pixel and the pixels around it.
Drift of the whole picture counts as shared noise. Pass the results to separation_check.
frames は (枚数, 高さ, 幅) の mm。0・NaN・max_range_mm 以上は欠測。画素ごとの標準偏差、その中央値、
雑音の連動の幅、使えた画素数を返す。幅は、ある画素と周囲の画素の相関の和の平方根。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_cell_separation](../../../../examples/robot_cell_separation.py) — `py -3.11 examples/robot_cell_separation.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`robot_separation`)

[separation_check](separation_check.md) · [separation_picture](separation_picture.md) · [depth_image](depth_image.md)

---
*Provenance: separation.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
