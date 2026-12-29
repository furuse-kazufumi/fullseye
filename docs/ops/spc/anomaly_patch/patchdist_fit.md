---
op: patchdist_fit
dim: spc
category: anomaly_patch
in: video
out: table
gpu: なし
examples: [poc_patch_anomaly]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# patchdist_fit — SPC `anomaly_patch` op

- **データ種**: `video` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.patchdist_fit(stack, patch=8, stride=4, scales=(1.0, 2.0, 4.0), groups=('gradient', 'gabor', 'lbp'), n_orient=4, shrinkage='auto', n_dims=None, seed=0, ridge=1e-06, pool='position')` (実装を直接呼ぶなら `import anomaly_patch; anomaly_patch.patchdist_fit(stack, patch=8, stride=4, scales=(1.0, 2.0, 4.0), groups=('gradient', 'gabor', 'lbp'), n_orient=4, shrinkage='auto', n_dims=None, seed=0, ridge=1e-06, pool='position')`、台帳から引くなら `opsspc.get("patchdist_fit")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Learn a normal distribution of the patch feature at every grid position from good images (``table``).

``stack`` is (n, H, W) or (n, H, W, 3) of good images, n >= 2, registered well enough that a
grid cell sees the same content. The feature is ``patch_features`` (same parameters). At
every cell the mean and the covariance (maximum likelihood, divided by n) of the D-dimensional
feature are estimated; n <= D makes the covariance singular, so the **shrinkage toward
tr(S)/D * I is declared**: ``"auto"`` is the Ledoit–Wolf analytic intensity per position,
a number in (0, 1] fixes it, ``"none"`` (or 0) is accepted only when n - 1 >= D and the
covariance is positive definite and otherwise refused. ``n_dims`` keeps a seeded random subset of the
D dimensions (the memory trick of the original method), ``ridge`` (relative to the median
variance, applied unless ``shrinkage="none"``) is a numerical floor against exactly constant
channels. ``pool="position"`` (default) estimates one distribution per grid cell, right when
the content is registered; ``pool="global"`` estimates ONE distribution from the patches of
all cells and images (n * gh * gw samples, overlapping patches are not independent), right
for a stationary texture whose content at a cell differs from image to image and which has
far more samples than dimensions.

Returns the model: per-position ``mean`` and ``precision`` (inverse of the shrunk
covariance), ``shrinkage_map`` and its mean ``shrinkage_mean``, ``n_train``, ``dim``,
``dims`` (kept channels), the feature parameters and ``image_shape``. Pass it to
``patchdist_score``.

Raises ``ValueError`` for fewer than two images, a singular covariance with
``shrinkage="none"``, a constant feature that stays singular, or invalid parameters.

特徴は順に計算し、位置ごとの精度行列が大きすぎる場合は学習前に拒否する。
Features are extracted a channel or a block of patches at a time. A position model still
stores a dense precision matrix at each cell; if the model is too large, reduce
``n_dims`` or increase ``stride``. Use ``pool="global"`` for a shared distribution.

>>> good = np.stack([np.full((8, 8), v) for v in (0.25, 0.5, 0.75)])
>>> model = patchdist_fit(good, stride=2, scales=(1.0,), groups=("intensity",), shrinkage=1.0)
>>> np.testing.assert_allclose(model["mean"], 0.5)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_patch_anomaly](../../../../examples/poc_patch_anomaly.py) — `py -3.11 examples/poc_patch_anomaly.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`anomaly_patch`)

[patch_features](patch_features.md) · [patchdist_score](patchdist_score.md) · [patchbank_fit](patchbank_fit.md) · [patchbank_score](patchbank_score.md)

---
*Provenance: anomaly_patch.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
