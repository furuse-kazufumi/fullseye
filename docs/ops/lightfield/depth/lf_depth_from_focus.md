---
op: lf_depth_from_focus
dim: lightfield
category: depth
in: lightfield
out: image2d
gpu: なし
examples: [lightfield_depth, plenoptic_decode_pipeline, poc_compound_eye, poc_lightfield_depth, poc_plenoptic_camera]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# lf_depth_from_focus — LIGHTFIELD `depth` op

- **データ種**: `lightfield` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.lf_depth_from_focus(lf, slopes=(-2.0, -1.0, 0.0, 1.0, 2.0), *, window=9, measure='laplacian', subpixel=True, interp='linear', edge='nearest')` (実装を直接呼ぶなら `import lightfield; lightfield.lf_depth_from_focus(lf, slopes=(-2.0, -1.0, 0.0, 1.0, 2.0), *, window=9, measure='laplacian', subpixel=True, interp='linear', edge='nearest')`、台帳から引くなら `opslightfield.get("lf_depth_from_focus")`)
- **台帳経由の戻り値**: `fullseye.ledger.lf_depth_from_focus(...)` は**宣言 out 型 `image2d` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が要るときは `fullseye.ledger.lf_depth_from_focus.raw(...)`、または `lightfield.lf_depth_from_focus` を直接呼ぶ。
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Per-pixel slope from the **sharpness peak** across the refocus sweep.

Refocus at every slope in *slopes*, measure local sharpness (*measure*:
``laplacian`` = summed modified Laplacian, the classical depth-from-focus
operator; ``variance`` = local variance; ``gradient`` = local gradient
energy) in a ``window x window`` neighbourhood, and take the slope at which
each pixel is sharpest. With ``subpixel=True`` (default) the peak is refined
by fitting a parabola through the winning sample and its two neighbours on a
**uniformly** spaced sweep — on a non-uniform sweep the refinement is
skipped rather than applied with the wrong spacing.

Unbiased where :func:`lf_epi_slope` is not: measured 2026-09-01 on a
5x5x64x64 synthetic field over a 121-point sweep from -3 to +3, the argmax
landed **exactly** on the true slope in 18 of 18 combinations (true slopes
0.0, +0.5, +1.0, +1.5, +2.0, -1.0 crossed with texture sigma 1.5 / 3.0 /
5.0 px), and the sub-pixel refinement left every one of them unmoved. Its
resolution, though, is whatever you put in *slopes* — it cannot see a plane
you never refocused on.

**That unbiased result holds only for integer and half-integer slopes, and
only with** ``interp="cubic"`` **in general.** The default ``"linear"``
shift blurs a view by an amount that depends on the fractional part of its
shift, so the sharpness peak is pulled toward slopes whose per-view shifts
are whole pixels — mostly toward 0. Measured 2026-11-04 on Fourier-exact
fields (``64x64``, texture sigma 1.5 / 3.0 px, 61-point sweep -1.5..1.5,
median of the map): with 7x7 views a true slope of +0.17 came back as
+0.019 (bias -0.151) and -0.16 as -0.018, with 15x15 views +0.05 came back
as +0.011; ``interp="cubic"`` kept every bias within 0.0037 over 28 cases,
at 3.75x the time (43.4 s vs 11.6 s in total). The default stays
``"linear"`` because on noisy integer-slope fields cubic is not better
(``examples/poc_compound_eye.py``: RMSE 0.010 linear vs 0.029 cubic px/view)
and other shipped examples rely on it. **Pass** ``interp="cubic"`` **whenever
the slopes you measure are fractional** — that is, for every real camera.
``tests/test_lightfield.py`` pins both numbers so this note cannot go stale.

Returns ``(slope_map, sharpness)``: the ``(H, W)`` map of estimated slopes
(in px per angular step) and the ``(H, W)`` peak focus-measure value, which
is the honest confidence — a textureless pixel has no sharpness peak, gets
an essentially arbitrary slope, and its ``sharpness`` is ~0. Threshold on it
rather than trusting the map everywhere.

**Raises** ``ValueError``: *lf* not a valid light field, *slopes* empty /
over :data:`MAX_STACK_SLICES` / over :data:`MAX_STACK_ELEMENTS` / containing
a non-finite or over-large value, an even or non-positive *window*, unknown
*measure* / *interp* / *edge*.

## 詳しい使い方ガイド

- [lightfield_depth ファミリ ガイド](../guides/lightfield_depth.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [lightfield_depth](../../../../examples/lightfield_depth.py) — `py -3.11 examples/lightfield_depth.py`
- [plenoptic_decode_pipeline](../../../../examples/plenoptic_decode_pipeline.py) — `py -3.11 examples/plenoptic_decode_pipeline.py`
- [poc_compound_eye](../../../../examples/poc_compound_eye.py) — `py -3.11 examples/poc_compound_eye.py`
- [poc_lightfield_depth](../../../../examples/poc_lightfield_depth.py) — `py -3.11 examples/poc_lightfield_depth.py`
- [poc_plenoptic_camera](../../../../examples/poc_plenoptic_camera.py) — `py -3.11 examples/poc_plenoptic_camera.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[lf_from_mla](../decode/lf_from_mla.md) · [lf_disparity_to_depth](lf_disparity_to_depth.md) · [lf_all_in_focus](lf_all_in_focus.md)

## 同カテゴリ(`depth`)

[lf_epi_slope](lf_epi_slope.md) · [lf_disparity_to_depth](lf_disparity_to_depth.md) · [lf_all_in_focus](lf_all_in_focus.md) · [lf_plenoptic_design](lf_plenoptic_design.md)

---
*Provenance: lightfield.py — LIGHTFIELD operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
