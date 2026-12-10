---
op: class_ndim_norm
dim: segmentation
category: classify
in: images × table
out: mask
halcon: class_ndim_norm
gpu: あり(許可リスト)
examples: [halcon_segmentation_tour, poc_surface_defect_classifiers]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# class_ndim_norm — SEGMENTATION `classify` op

- **データ種**: `images × table` → `mask`
- **呼び出し**: `import fullseye as fs; fs.ledger.class_ndim_norm(feature_images, model, thresh=3.0)` (実装を直接呼ぶなら `import segmentation; segmentation.class_ndim_norm(feature_images, model, thresh=3.0)`、台帳から引くなら `opssegmentation.get("class_ndim_norm")`)
- **HALCON 相当**: `class_ndim_norm`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

## 使い方

ND 特徴画像を学習済み正規分布クラスで分類(Mahalanobis 距離 < thresh)(class_ndim_norm)。
feature_images: (H,W,D) or D 枚の 2D。

NaN/±inf は ``ValueError`` で拒否する。
Feature images must be finite before Mahalanobis distances are evaluated.

## 詳しい使い方ガイド

- [halcon_segmentation ファミリ ガイド](../guides/halcon_segmentation.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [halcon_segmentation_tour](../../../../examples/halcon_segmentation_tour.py) — `py -3.11 examples/halcon_segmentation_tour.py`
- [poc_surface_defect_classifiers](../../../../examples/poc_surface_defect_classifiers.py) — `py -3.11 examples/poc_surface_defect_classifiers.py`

## 型が繋がる次の op(`mask` を入力に取れる)

[class_2dim_sup](class_2dim_sup.md) · [expand_gray](../grow/expand_gray.md) · [chan_vese_energy](../contour/chan_vese_energy.md) · [chan_vese_evolve](../contour/chan_vese_evolve.md) · [morph_chan_vese](../contour/morph_chan_vese.md) · [morph_geodesic_ac](../contour/morph_geodesic_ac.md) · [level_set_reinit](../contour/level_set_reinit.md) · [drle_evolve](../contour/drle_evolve.md)

## 同カテゴリ(`classify`)

[class_2dim_sup](class_2dim_sup.md) · [class_2dim_unsup](class_2dim_unsup.md) · [learn_ndim_norm](learn_ndim_norm.md) · [classify_image_class_lut](classify_image_class_lut.md) · [fisher_lda_fit](fisher_lda_fit.md) · [fisher_lda_score](fisher_lda_score.md)

---
*Provenance: segmentation.py — SEGMENTATION operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
