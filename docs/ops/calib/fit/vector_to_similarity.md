---
op: vector_to_similarity
dim: calib
category: fit
in: keypoints
out: matrix
halcon: vector_to_similarity
gpu: なし
examples: [poc_document_scan, poc_star_astrometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# vector_to_similarity — CALIB `fit` op

- **データ種**: `keypoints` → `matrix`
- **呼び出し**: `import fullseye as fs; fs.ledger.vector_to_similarity(src, dst) -> 'np.ndarray'` (実装を直接呼ぶなら `import fit_transform; fit_transform.vector_to_similarity(src, dst) -> 'np.ndarray'`、台帳から引くなら `opscalib.get("vector_to_similarity")`)
- **HALCON 相当**: `vector_to_similarity`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

対応点から 2D 相似変換(回転+スケール+並進、Umeyama)を求める(vector_to_similarity)。

fail-closed: 対応が 2 組未満・数が合わない・非有限・src の点が全部 1 点に重なる
(尺度が 0 割りになる)ときは ``ValueError``。

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_document_scan](../../../../examples/poc_document_scan.py) — `py -3.11 examples/poc_document_scan.py`
- [poc_star_astrometry](../../../../examples/poc_star_astrometry.py) — `py -3.11 examples/poc_star_astrometry.py`

## 型が繋がる次の op(`matrix` を入力に取れる)

[project_hom_point_hom_mat3d](../project/project_hom_point_hom_mat3d.md)

## 同カテゴリ(`fit`)

[vector_to_rigid](vector_to_rigid.md) · [vector_angle_to_rigid](vector_angle_to_rigid.md) · [hom_vector_to_proj_hom_mat2d](hom_vector_to_proj_hom_mat2d.md)

---
*Provenance: fit_transform.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
