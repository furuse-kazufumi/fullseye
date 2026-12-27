---
op: patchbank_score
dim: spc
category: anomaly_patch
in: image2d × table
out: table
gpu: なし
examples: [poc_ai_built_inspection_scored, poc_patch_anomaly]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# patchbank_score — SPC `anomaly_patch` op

- **データ種**: `image2d × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.patchbank_score(image, model, k=1, smooth=4.0)` (実装を直接呼ぶなら `import anomaly_patch; anomaly_patch.patchbank_score(image, model, k=1, smooth=4.0)`、台帳から引くなら `opsspc.get("patchbank_score")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Score one image by the distance of each patch to its ``k`` nearest good patches in the bank (``table``).

``model`` comes from ``patchbank_fit``; ``image`` must have the training images' shape. The
distance (Euclidean, in standardised feature space; the mean over the k nearest) is computed
exactly by brute force, interpolated to the image size and smoothed by a Gaussian of
``smooth`` px. Returns ``map`` (H, W), ``grid`` (raw distances), ``image_score`` (maximum of
the smoothed map), ``k``, ``smooth`` and ``scale_checked`` (True: the image is seen to be on the
pixel scale of the good images; False: this cannot be told, see ``patchdist_score``).

Raises ``ValueError`` for a model that is not a ``patchbank_fit`` result, a different image
shape, ``k`` larger than the bank, a negative / non-finite ``smooth``, or an image on another
pixel scale than the good images (integer vs float dtype, or most of the image many times brighter
or darker and beyond their scale, as 0..1 against 0..255); a defect within that scale is scored.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_ai_built_inspection_scored](../../../../examples/poc_ai_built_inspection_scored.py) — `py -3.11 examples/poc_ai_built_inspection_scored.py`
- [poc_patch_anomaly](../../../../examples/poc_patch_anomaly.py) — `py -3.11 examples/poc_patch_anomaly.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md)

## 同カテゴリ(`anomaly_patch`)

[patch_features](patch_features.md) · [patchdist_fit](patchdist_fit.md) · [patchdist_score](patchdist_score.md) · [patchbank_fit](patchbank_fit.md)

---
*Provenance: anomaly_patch.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
