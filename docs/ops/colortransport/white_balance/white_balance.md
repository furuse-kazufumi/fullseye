---
op: white_balance
dim: colortransport
category: white_balance
in: rgbimage × table
out: rgbimage
gpu: なし
examples: [color_inspection_under_changing_light, poc_white_balance]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# white_balance — COLORTRANSPORT `white_balance` op

- **データ種**: `rgbimage × table` → `rgbimage`
- **呼び出し**: `import fullseye as fs; fs.ledger.white_balance(rgb, illuminant, *, encoding=None, card_value=None, full_scale=None, return_info=False)` (実装を直接呼ぶなら `import colorconstancy; colorconstancy.white_balance(rgb, illuminant, *, encoding=None, card_value=None, full_scale=None, return_info=False)`、台帳から引くなら `opscolortransport.get("white_balance")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Take the colour of the light out of a picture, in linear light.

*illuminant*: linear RGB, or the dict of ``illuminant_estimate``. Each channel of the linear image is divided by the light
scaled to green = 1, clipped to [0, 1] and encoded back.

``encoding`` defaults to the estimate's, or to ``"srgb"`` for a light given as 3 values.

The green channel is left as it is, so a change of the exposure stays (0.7 times the light: Delta E 2000 about 8).
``card_value=`` (linear, the card's reflectance, 0.18 for an 18 % card) takes it out as well: the image is scaled so
that the card of the estimate comes out at that value. It needs an estimate from a reference.

**Clipped pixels** have lost their colour, however good the card is: those at the sensor's end in the picture (0.98, or
the ``saturation=`` and ``clip_levels`` of the estimate) and those that go above 1 when the light is taken out. Over
0.1 % of the pixels give a UserWarning with their number and place. ``return_info=True`` returns ``(image, info)``:
``info["clipped"]`` as in ``illuminant_estimate`` (any number of pixels) and ``info["clipped_mask"]``, (H, W), so that
``info["clipped_mask"][part].any()`` says whether a part can be judged.

``full_scale`` is the value that stands for 1 (see ``illuminant_estimate``); it goes along with the estimate.

An estimate whose ``for_pass_fail`` is False gives a UserWarning with the reason: the picture may look right, a
part's colour cannot be judged on it. Mixed light found by several cards is refused.

## 背景知識ガイド(この op の手前にある物理・規約)

- [colorimetry](../../2d/guides/colorimetry.md) — 測色と分光の知識 — 色は「分光 × 光源 × 観測者」でしか決まらない

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [color_inspection_under_changing_light](../../../../examples/color_inspection_under_changing_light.py) — `py -3.11 examples/color_inspection_under_changing_light.py`
- [poc_white_balance](../../../../examples/poc_white_balance.py) — `py -3.11 examples/poc_white_balance.py`

## 型が繋がる次の op(`rgbimage` を入力に取れる)

[color_transfer](../matching/color_transfer.md) · [illuminant_estimate](illuminant_estimate.md)

## 同カテゴリ(`white_balance`)

[illuminant_estimate](illuminant_estimate.md)

---
*Provenance: colorconstancy.py — COLORTRANSPORT operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
