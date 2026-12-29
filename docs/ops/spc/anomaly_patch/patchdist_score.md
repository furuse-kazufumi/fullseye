---
op: patchdist_score
dim: spc
category: anomaly_patch
in: image2d × table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# patchdist_score — SPC `anomaly_patch` op

- **データ種**: `image2d × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.patchdist_score(image, model, smooth=4.0)` (実装を直接呼ぶなら `import anomaly_patch; anomaly_patch.patchdist_score(image, model, smooth=4.0)`、台帳から引くなら `opsspc.get("patchdist_score")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Score one image against a per-position normal distribution: the Mahalanobis distance per patch (``table``).

``model`` comes from ``patchdist_fit``; ``image`` must have the training images' shape. The
grid of distances ``sqrt((x - mu)' P (x - mu))`` is interpolated (bilinear, between patch
centres) to the image size and smoothed by a Gaussian of ``smooth`` px (0 = no smoothing).
Returns ``map`` (H, W; higher = more anomalous), ``grid`` (the raw distances),
``image_score`` (the maximum of the smoothed map), ``smooth`` and ``scale_checked``: True when the
image is seen to be on the pixel scale of the good images. **False = this cannot be told**, so make
sure of it yourself: most of the picture is far brighter or darker (the light, a large defect, or
12 bit against 8 bit as floats), or the model was saved before 1.3.7 and does not hold the scale.

Raises ``ValueError`` for a model that is not a ``patchdist_fit`` result, a different image
shape, a negative / non-finite ``smooth``, or an image on another pixel scale than the good ones
(as 0..1 against 0..255, or 8 against 12 or 16 bit integers); a defect within that scale is scored.

選んだ特徴だけを保持し、格子上の距離は分割して求める。
Only the selected channels are retained. Grid distances are evaluated in row blocks.

>>> good = np.stack([np.full((8, 8), v) for v in (0.25, 0.5, 0.75)])
>>> model = patchdist_fit(good, stride=2, scales=(1.0,), groups=("intensity",), shrinkage=1.0)
>>> np.testing.assert_allclose(patchdist_score(good[1], model)["map"], 0.0, atol=1e-12)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`anomaly_patch`)

[patch_features](patch_features.md) · [patchdist_fit](patchdist_fit.md) · [patchbank_fit](patchbank_fit.md) · [patchbank_score](patchbank_score.md)

---
*Provenance: anomaly_patch.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
