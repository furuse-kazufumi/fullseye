---
op: find_caltab
dim: calib
category: target
in: image2d
out: keypoints
halcon: find_caltab
gpu: なし
examples: [poc_caltab_chain_truth]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# find_caltab — CALIB `target` op

- **データ種**: `image2d` → `keypoints`
- **呼び出し**: `import fullseye as fs; fs.ledger.find_caltab(image, thresh=0.5)` (実装を直接呼ぶなら `import caltab; caltab.find_caltab(image, thresh=0.5)`、台帳から引くなら `opscalib.get("find_caltab")`)
- **HALCON 相当**: `find_caltab`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像から校正板の円マーク中心を検出(連結成分の重心)(find_caltab)。

``image > thresh`` で 2 値化した連結成分の、**画素数の** 重心(画素の明るさは使わない)。
縁の画素が入るか入らないかで中心が動くので、雑音の無い円でも誤差が残る(半径 2 / 3 / 5 / 8 px で
最大 0.25 / 0.29 / 0.26 / 0.12 px、rms 0.05〜0.10 px、一定の偏りは無い)。精度が要るときは、返った
中心のまわりの窓で背景を引いた明るさの重心を取り直す(同じ画像で 0.01 px 以下)か、マークを大きく写す。
``find_calib_object`` / ``find_marks_and_pose`` もこの中心を使う。
Centres are centroids of the binary components; grey values are not used.

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_caltab_chain_truth](../../../../examples/poc_caltab_chain_truth.py) — `py -3.11 examples/poc_caltab_chain_truth.py`

## 型が繋がる次の op(`keypoints` を入力に取れる)

[image_to_world_plane](../plane/image_to_world_plane.md) · [camera_calibration](../calibrate/camera_calibration.md) · [camera_calibration_lm](../calibrate/camera_calibration_lm.md) · [stereo_calibration_lm](../calibrate/stereo_calibration_lm.md) · [rs_estimate_from_line](../rolling_shutter/rs_estimate_from_line.md) · [vector_to_rigid](../fit/vector_to_rigid.md) · [vector_to_similarity](../fit/vector_to_similarity.md) · [hom_vector_to_proj_hom_mat2d](../fit/hom_vector_to_proj_hom_mat2d.md)

## 同カテゴリ(`target`)

[caltab_points](caltab_points.md) · [create_caltab](create_caltab.md) · [gen_caltab](gen_caltab.md) · [sim_caltab](sim_caltab.md) · [disp_caltab](disp_caltab.md)

---
*Provenance: caltab.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
