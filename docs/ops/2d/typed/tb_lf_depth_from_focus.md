---
op: tb_lf_depth_from_focus
dim: 2d
category: typed
in: lightfield
out: image
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# tb_lf_depth_from_focus — 2D `typed` op

- **データ種**: `lightfield` → `image`
- **呼び出し**: `fullseye.apply(img, "tb_lf_depth_from_focus", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: なし(CPU 参照実装のみ)

![tb_lf_depth_from_focus: input → output](../../_fig/tb_lf_depth_from_focus.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*出力は viridis 風の疑似カラー(暗い紫 = 小、黄 = 大)。距離・位相・向き・深度のような「量の場」を読むため。*

*つまみ a は 4 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 4 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![tb_lf_depth_from_focus: stages](../../_fig/tb_lf_depth_from_focus.chain.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![tb_lf_depth_from_focus: other inputs](../../_fig/tb_lf_depth_from_focus.inputs.jpg)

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

Typed bridge of the lightfield op ``lf_depth_from_focus`` into the 2-D evolution registry: the same implementation, called under the ``op(v, a, b)`` convention. This op has no tunable parameter; ``a`` and ``b`` are unused.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
img_to_lightfield 0.50 0.50
tb_lf_depth_from_focus 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

次の例は元の台帳 op `lf_depth_from_focus` を呼ぶもの。この橋渡し op は同じ実装を `fn(v, a, b)` 規約に合わせただけなので、挙動はそのまま当てはまる(呼び出し形だけ違う)。
- [lightfield_depth](../../../../examples/lightfield_depth.py) — `py -3.11 examples/lightfield_depth.py`
- [plenoptic_decode_pipeline](../../../../examples/plenoptic_decode_pipeline.py) — `py -3.11 examples/plenoptic_decode_pipeline.py`
- [poc_compound_eye](../../../../examples/poc_compound_eye.py) — `py -3.11 examples/poc_compound_eye.py`
- [poc_lightfield_depth](../../../../examples/poc_lightfield_depth.py) — `py -3.11 examples/poc_lightfield_depth.py`
- [poc_plenoptic_camera](../../../../examples/poc_plenoptic_camera.py) — `py -3.11 examples/poc_plenoptic_camera.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`typed`)

[tb_points_to_voxel](tb_points_to_voxel.md) · [tb_estimate_point_normals](tb_estimate_point_normals.md) · [tb_iss_keypoints](tb_iss_keypoints.md) · [tb_project_points](tb_project_points.md) · [tb_render_point_depth](tb_render_point_depth.md) · [tb_points_render](tb_points_render.md) · [tb_statistical_outlier_removal](tb_statistical_outlier_removal.md) · [tb_radius_outlier_removal](tb_radius_outlier_removal.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
