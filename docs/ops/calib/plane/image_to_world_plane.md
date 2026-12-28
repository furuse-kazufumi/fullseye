---
op: image_to_world_plane
dim: calib
category: plane
in: keypoints
out: keypoints
gpu: なし
examples: [poc_document_scan, poc_matrix_code_reading, poc_wound_area_tracking]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# image_to_world_plane — CALIB `plane` op

- **データ種**: `keypoints` → `keypoints`
- **呼び出し**: `import fullseye as fs; fs.ledger.image_to_world_plane(image_points, homography)` (実装を直接呼ぶなら `import calib; calib.image_to_world_plane(image_points, homography)`、台帳から引くなら `opscalib.get("image_to_world_plane")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像点を平面ホモグラフィで world 平面(z=0)へ写す(image_to_world_plane)。

規約に依らず ``homography`` を点に **そのまま** 適用する: H を (x=col, y=row)
で推定したなら点も (col, row) で渡す(``camera_calibration`` の
``homographies`` は (x,y)→(col,row) なので、その逆行列をこの向きで使う)。

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_document_scan](../../../../examples/poc_document_scan.py) — `py -3.11 examples/poc_document_scan.py`
- [poc_matrix_code_reading](../../../../examples/poc_matrix_code_reading.py) — `py -3.11 examples/poc_matrix_code_reading.py`
- [poc_wound_area_tracking](../../../../examples/poc_wound_area_tracking.py) — `py -3.11 examples/poc_wound_area_tracking.py`

## 型が繋がる次の op(`keypoints` を入力に取れる)

[camera_calibration](../calibrate/camera_calibration.md) · [camera_calibration_lm](../calibrate/camera_calibration_lm.md) · [stereo_calibration_lm](../calibrate/stereo_calibration_lm.md) · [rs_estimate_from_line](../rolling_shutter/rs_estimate_from_line.md) · [vector_to_rigid](../fit/vector_to_rigid.md) · [vector_to_similarity](../fit/vector_to_similarity.md) · [hom_vector_to_proj_hom_mat2d](../fit/hom_vector_to_proj_hom_mat2d.md)

## 同カテゴリ(`plane`)

[image_points_to_world_plane](image_points_to_world_plane.md) · [contour_to_world_plane_xld](contour_to_world_plane_xld.md) · [gen_image_to_world_plane_map](gen_image_to_world_plane_map.md) · [gen_radial_distortion_map](gen_radial_distortion_map.md)

---
*Provenance: calib.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
