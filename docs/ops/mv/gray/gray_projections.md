---
op: gray_projections
dim: mv
category: gray
in: image2d
out: table
halcon: gray_projections
gpu: なし
examples: [machine_vision_tour, poc_real_typewritten_ocr]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.1  # fullseye lib version this note was generated for
---

# gray_projections — MV `gray` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.gray_projections(image, region=None)` (実装を直接呼ぶなら `import image_gray; image_gray.gray_projections(image, region=None)`、台帳から引くなら `opsmv.get("gray_projections")`)
- **HALCON 相当**: `gray_projections`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

灰色値の行ごとと列ごとの平均を返す(gray_projections)。

``horizontal`` は長さ H(各行の平均)、``vertical`` は長さ W(各列の平均)。``region`` の
画素だけで平均し、領域の画素が 1 つも無い行と列は 0.0 を返す(理由: 平均する画素が無い)。
空の入力(``image`` が 0 要素)は ValueError。
該当する行や列があれば知らせを出す。 Rows or columns with no selected pixels trigger a warning.

## 詳しい使い方ガイド

- [machine_vision_classics ファミリ ガイド](../guides/machine_vision_classics.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [machine_vision_tour](../../../../examples/machine_vision_tour.py) — `py -3.11 examples/machine_vision_tour.py`
- [poc_real_typewritten_ocr](../../../../examples/poc_real_typewritten_ocr.py) — `py -3.11 examples/poc_real_typewritten_ocr.py`

## 型が繋がる次の op(`table` を入力に取れる)

[map_image](../resample/map_image.md) · [rectify_to_world_plane](../resample/rectify_to_world_plane.md) · [change_radial_distortion_image](../resample/change_radial_distortion_image.md) · [find_ncc_models](../detect/find_ncc_models.md) · [run_bg_esti](../tracking/run_bg_esti.md) · [give_bg_esti](../tracking/give_bg_esti.md) · [update_bg_esti](../tracking/update_bg_esti.md) · [classify_class_gmm](../classify/classify_class_gmm.md)

## 同カテゴリ(`gray`)

[atan2_image](atan2_image.md) · [area_center_gray](area_center_gray.md) · [gray_features](gray_features.md) · [gray_histo](gray_histo.md) · [get_grayval_contour_xld](get_grayval_contour_xld.md)

---
*Provenance: image_gray.py — MV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
