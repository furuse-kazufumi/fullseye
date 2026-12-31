---
op: varmodel_score
dim: spc
category: variation
in: image2d × table
out: table
gpu: なし
examples: [poc_good_sample_variation_model, poc_patch_anomaly, shape_match_deform_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# varmodel_score — SPC `variation` op

- **データ種**: `image2d × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.varmodel_score(image, model, mask=None, align='check')` (実装を直接呼ぶなら `import varmodel; varmodel.varmodel_score(image, model, mask=None, align='check')`、台帳から引くなら `opsspc.get("varmodel_score")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Score one image against a ``varmodel_fit`` model: z map in sigmas, out-of-band map and a per-region explanation (``table``).

``z = (image - center) / spread`` on valid pixels (0 elsewhere); a pixel is out of band
when ``|z| > k``. Out-of-band pixels are grouped into 8-connected regions; each region
reports ``area``, ``peak_z`` (signed, the largest |z|), ``mean_abs_z``, ``polarity``
(``bright`` / ``dark`` / ``mixed``), ``centroid`` (row, col), ``bbox`` (r0, c0, r1, c1,
exclusive end) and ``peak_pos``; regions are sorted by |peak_z| (rounded to 1e-9, ties by
label order). Also returns ``z``, ``exceed``, ``valid`` (scored pixels, image grid), ``n_exceed``, ``n_valid``, ``k``, ``far``,
``expected_false`` = far * n_valid and ``count_pvalue`` = P(Binomial(n_valid, far) >=
n_exceed) — that p-value assumes independent pixels and is optimistic for spatially
correlated noise (reported, not used to decide).

The declared rate holds for images taken as the model's were. ``z_trend`` is the largest
|value| at the corners of a plane fitted to ``z`` on the in-band pixels: about 0 when the
pixels vary independently, above 1 (sigma) after a change of light or of lot. When it is above 1
and more than three times the expected number of pixels is out of band, a ``RuntimeWarning``
says that ``far`` does not hold for this image (R087 item 05: a light that changes by 5 %
across a good part flags 5.4 % of its pixels against a declared 0.1 %). A local defect
does not move the plane. Nothing else changes.

Alignment: the image's translation against the model centre is measured as in
``varmodel_alignment`` and returned as ``offset``. ``align="check"`` REFUSES an image
displaced by more than the model's ``max_misalign_px``; ``align="translate"`` registers it
to the model by a Fourier shift, computes z in model coordinates and maps ``z`` /
``exceed`` back onto the image grid by the rounded offset (the pixels outside the overlap of
image and model are invalid, on the side the shift hides), so the maps line up with masks
drawn on the original image. ``mask`` is on the image grid.

``n_unseen`` is the number of pixels asked for (the mask, or the whole image) that were NOT
scored: read it together with ``n_exceed``, which says nothing about them. With a ``mask`` a
``RuntimeWarning`` gives it too; when no pixel asked for can be scored, a ``ValueError``.

Raises ``ValueError`` when ``image`` is empty / not 2-D / non-finite, its shape differs
from the model, ``model`` lacks the fitted keys, ``mask`` has the wrong shape, ``align`` is
unknown, or the image is misaligned (``check``) / displaced by more than a quarter of the
image (``translate``).

学習時と同じ型と画素尺度を使う。画素値が同じでも型の変換が拒否される場合や、尺度の違いを見逃す場合がある。
Use the training dtype and pixel scale. The check raises ``ValueError`` for detected scale mismatches.
It can reject a lossless cast or miss a scale mismatch.
Older models without scale metadata are scored as before.

>>> good = np.stack([np.full((8, 8), v, dtype=np.uint8) for v in (99, 100, 101)])
>>> model = varmodel_fit(good, spread="std")
>>> varmodel_score(np.full((8, 8), 101.0), model)["z"][0, 0].item()
1.0

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_good_sample_variation_model](../../../../examples/poc_good_sample_variation_model.py) — `py -3.11 examples/poc_good_sample_variation_model.py`
- [poc_patch_anomaly](../../../../examples/poc_patch_anomaly.py) — `py -3.11 examples/poc_patch_anomaly.py`
- [shape_match_deform_inspect](../../../../examples/shape_match_deform_inspect.py) — `py -3.11 examples/shape_match_deform_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`variation`)

[varmodel_alignment](varmodel_alignment.md) · [varmodel_band_k](varmodel_band_k.md) · [varmodel_fit](varmodel_fit.md) · [varmodel_calibrate](varmodel_calibrate.md)

---
*Provenance: varmodel.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
