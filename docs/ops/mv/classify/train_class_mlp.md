---
op: train_class_mlp
dim: mv
category: classify
in: matrix
out: table
halcon: train_class_mlp
gpu: なし
examples: [machine_vision_tour, poc_real_typewritten_ocr, poc_surface_defect_classifiers]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# train_class_mlp — MV `classify` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.train_class_mlp(features, labels, hidden=8, epochs=300)` (実装を直接呼ぶなら `import final_genuine2; final_genuine2.train_class_mlp(features, labels, hidden=8, epochs=300)`、台帳から引くなら `opsmv.get("train_class_mlp")`)
- **HALCON 相当**: `train_class_mlp`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

MLP 分類器を学習(train_class_mlp)。

``features`` は (N, D)、``labels`` は (N,)。特徴は学習データの平均・標準偏差で標準化し、
その値をモデル(``mu`` / ``sd``)に残す —— ``classify_image_class_mlp`` が同じ変換をかける。
戻り値は ``classify_image_class_mlp`` にそのまま渡せる dict。
空の入力(``features`` が 0 要素)は ValueError。

学習は素の勾配降下で ``epochs`` 回(既定 300)。**回数が足りずに学習が終わっていないことがある**
(R087 の 11 件の 07): 10 クラス・32 特徴・4000 行の作り物で、300 回の損失 0.58・正解率 77 %、
10000 回で 0.35・84 %。戻り値の ``loss``(最後の損失)、``loss_drop_last_tenth``(最後の 1 割の回で
損失が下がった量を、当てずっぽうの損失 ln(クラス数) で割った値)、``settled``(それが 0.5 % 未満なら True)で確かめられ、``settled`` が False の
ときは RuntimeWarning で ``epochs`` を増やすよう知らせる(``epochs`` が 10 未満なら確かめない)。

## 詳しい使い方ガイド

- [machine_vision_classics ファミリ ガイド](../guides/machine_vision_classics.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [machine_vision_tour](../../../../examples/machine_vision_tour.py) — `py -3.11 examples/machine_vision_tour.py`
- [poc_real_typewritten_ocr](../../../../examples/poc_real_typewritten_ocr.py) — `py -3.11 examples/poc_real_typewritten_ocr.py`
- [poc_surface_defect_classifiers](../../../../examples/poc_surface_defect_classifiers.py) — `py -3.11 examples/poc_surface_defect_classifiers.py`

## 型が繋がる次の op(`table` を入力に取れる)

[map_image](../resample/map_image.md) · [rectify_to_world_plane](../resample/rectify_to_world_plane.md) · [change_radial_distortion_image](../resample/change_radial_distortion_image.md) · [find_ncc_models](../detect/find_ncc_models.md) · [run_bg_esti](../tracking/run_bg_esti.md) · [give_bg_esti](../tracking/give_bg_esti.md) · [update_bg_esti](../tracking/update_bg_esti.md) · [classify_class_gmm](classify_class_gmm.md)

## 同カテゴリ(`classify`)

[train_class_gmm](train_class_gmm.md) · [classify_class_gmm](classify_class_gmm.md) · [evaluate_class_gmm](evaluate_class_gmm.md) · [train_class_knn](train_class_knn.md) · [classify_class_knn](classify_class_knn.md) · [classify_class_mlp](classify_class_mlp.md) · [train_class_svm](train_class_svm.md) · [classify_class_svm](classify_class_svm.md)

---
*Provenance: final_genuine2.py — MV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
