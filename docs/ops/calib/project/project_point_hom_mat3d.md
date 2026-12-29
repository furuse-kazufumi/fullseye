---
op: project_point_hom_mat3d
dim: calib
category: project
in: points
out: keypoints
halcon: project_point_hom_mat3d
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# project_point_hom_mat3d — CALIB `project` op

- **データ種**: `points` → `keypoints`
- **呼び出し**: `import fullseye as fs; fs.ledger.project_point_hom_mat3d(points_3d, hom_mat3d)` (実装を直接呼ぶなら `import calib; calib.project_point_hom_mat3d(points_3d, hom_mat3d)`、台帳から引くなら `opscalib.get("project_point_hom_mat3d")`)
- **HALCON 相当**: `project_point_hom_mat3d`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

4x4 or 3x4 射影行列 P=K[R|t] で 3D 点を投影し画素 (row, col) を返す(project_point_hom_mat3d)。

``project_3d_point`` と同じ (row, col) 規約
(2026-09-02 以前は (x, y) を返しており兄弟 API と食い違っていた)。

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`keypoints` を入力に取れる)

[image_to_world_plane](../plane/image_to_world_plane.md) · [camera_calibration](../calibrate/camera_calibration.md) · [camera_calibration_lm](../calibrate/camera_calibration_lm.md) · [stereo_calibration_lm](../calibrate/stereo_calibration_lm.md) · [rs_estimate_from_line](../rolling_shutter/rs_estimate_from_line.md) · [vector_to_rigid](../fit/vector_to_rigid.md) · [vector_to_similarity](../fit/vector_to_similarity.md) · [hom_vector_to_proj_hom_mat2d](../fit/hom_vector_to_proj_hom_mat2d.md)

## 同カテゴリ(`project`)

[project_3d_point](project_3d_point.md) · [project_hom_point_hom_mat3d](project_hom_point_hom_mat3d.md)

---
*Provenance: calib.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
