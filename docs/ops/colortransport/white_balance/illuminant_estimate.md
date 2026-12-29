---
op: illuminant_estimate
dim: colortransport
category: white_balance
in: rgbimage
out: table
gpu: なし
examples: [color_inspection_under_changing_light, poc_white_balance]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# illuminant_estimate — COLORTRANSPORT `white_balance` op

- **データ種**: `rgbimage` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.illuminant_estimate(rgb, method=None, *, reference=None, encoding='srgb', p=6.0, sigma=1.0, percentile=99.0, saturation=0.98, mask=None, tiles=4, mixed_deg=3.0, full_scale=None)` (実装を直接呼ぶなら `import colorconstancy; colorconstancy.illuminant_estimate(rgb, method=None, *, reference=None, encoding='srgb', p=6.0, sigma=1.0, percentile=99.0, saturation=0.98, mask=None, tiles=4, mixed_deg=3.0, full_scale=None)`、台帳から引くなら `opscolortransport.get("illuminant_estimate")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Estimate the colour of the light in a picture, from a grey card or from the scene, and say whether it is good enough for
a pass / fail.

``method`` defaults to ``"reference"`` when ``reference=`` is given and to ``"gray_world"`` otherwise.

Returns ``illuminant`` (linear RGB, green = 1), ``gains`` (``1 / illuminant``), ``method``, ``encoding``,
``for_pass_fail`` (True only from a card with nothing wrong found: False means for looks, not for judging a
part's colour; the first of the ``notes`` says why, or what cannot be told), ``card`` (from a reference: ``level``, the
mean linear RGB; ``unreadable``, the labels of cards too dark to read; ``uncertainty_deg``, one standard error of the
light; ``spread_deg``, how far apart the lights on pieces of one card are; ``two_lights_deg``, how far apart two lights
in a fine pattern on it are, 0 when none is found, and ``two_lights_limit_deg``, what the noise would hide),
``clipped`` (the pixels of the whole image that lose their colour: ``count``, ``share``, ``by_channel``, ``box`` = first
row, first column, last row + 1, last column + 1, or None; the same under ``input``, clipped in the picture, and
``output``, above 1 once the light is taken out), ``clip_levels`` (per channel, where the picture counts as clipped),
``full_scale``, ``saturated_share`` (of the pixels looked at), ``mixed`` (``detected``, ``spread_deg`` and, without a
reference, ``p_value`` and ``map``: the pieces' lights, NaN where a piece had nothing; with several references
``lights`` in the order of ``labels``, NaN for an unreadable card; None with one reference or ``tiles=1``), ``notes``, ``checked`` and
``not_checked`` (what this image cannot show).

``full_scale`` is the pixel value that stands for 1, the sensor's upper limit: 4095 for 12-bit data in a 16-bit image,
65535 to say that a dark 16-bit picture uses the whole scale. Default: the dtype's largest value; floats are in [0, 1].
For an sRGB picture that stops at 235 of 255 the curve still belongs to 255: use ``saturation=235 / 255`` there.

## 背景知識ガイド(この op の手前にある物理・規約)

- [colorimetry](../../2d/guides/colorimetry.md) — 測色と分光の知識 — 色は「分光 × 光源 × 観測者」でしか決まらない

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [color_inspection_under_changing_light](../../../../examples/color_inspection_under_changing_light.py) — `py -3.11 examples/color_inspection_under_changing_light.py`
- [poc_white_balance](../../../../examples/poc_white_balance.py) — `py -3.11 examples/poc_white_balance.py`

## 型が繋がる次の op(`table` を入力に取れる)

[white_balance](white_balance.md)

## 同カテゴリ(`white_balance`)

[white_balance](white_balance.md)

---
*Provenance: colorconstancy.py — COLORTRANSPORT operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
