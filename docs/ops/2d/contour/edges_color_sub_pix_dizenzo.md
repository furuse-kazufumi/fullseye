---
op: edges_color_sub_pix_dizenzo
dim: 2d
category: contour
in: color
out: contour
gpu: なし
examples: [colour_subpixel_edge, gallery2d_contour_measure]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# edges_color_sub_pix_dizenzo — 2D `contour` op

- **データ種**: `color` → `contour`
- **呼び出し**: `fullseye.apply(img, "edges_color_sub_pix_dizenzo", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: なし(CPU 参照実装のみ)

![edges_color_sub_pix_dizenzo: input → output](../../_fig/edges_color_sub_pix_dizenzo.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![edges_color_sub_pix_dizenzo: knob a sweep](../../_fig/edges_color_sub_pix_dizenzo.a.jpg)

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![edges_color_sub_pix_dizenzo: stages](../../_fig/edges_color_sub_pix_dizenzo.chain.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![edges_color_sub_pix_dizenzo: other inputs](../../_fig/edges_color_sub_pix_dizenzo.inputs.jpg)

## 使い方

等輝度の色境界も、RGB の勾配テンソルからサブピクセル輪郭として検出する。

入力は有限な非負のグレー、1 チャネル、RGB、RGBA。α は使わない。
一様な正のゲインに対して強度以外は不変。全チャネルの勾配がそれぞれ画像全体で一定なら空を返す。
非線形の滑らかな勾配は検出されることがある。
``a`` は最大強度に対するしきい値 ``0.15 + 0.5*a`` を決める。``b`` は未使用。
局所の接線に沿う複数の走査線から、ぼけた段差の法線と位置を推定する。
曲がりが大きい箇所では窓を短くする。近接する境界や交差、飽和が疑われる窓では
Sobel 強度の放物線補間に戻る。端値に触れる窓には段差の両側の裾が観測できることを求める。
飽和していない直線でも、急峻な段差や量子化で裾が見えない場合や、ぼけと雑音で
単一の段差と融合した段差を区別できない場合は放物線補間を使う。短い輪郭や画像枠で
切れた窓などで有効な走査線が足りない場合も同様。孤立した直線段差に直線モデルを
採用した場合は、走査線ごとに一つの交点を返す。
弱い境界はしきい値で消えうる。

両側が滑らかでコントラストが高い、単独の境界に向く。飽和していない逆光の
シルエットや加工品の直線端が例。模様のある普通の保留写真では、サブピクセルの
移動再現性は改善しなかった。

戻り値は XLD の ``shape`` と ``cs`` (行, 列) と、点ごとの ``direction``、
``strength``、``snr``、``refined``、``standard_error`` を含む。
``refined`` は段差モデルを採用した点で真、放物線補間の点で偽。
``standard_error`` は法線方向の位置誤差の概算値 [px]。標本化、量子化、
モデルのずれを含む。飽和や段差の融合などで位置の誤差を推定できない点では NaN。
法線角は列軸から行軸へのラジアンで、符号は区別しない。
強度はチャネル平均テンソルの最大固有値の平方根。SNR は強度を画像の推定雑音
(Sobel 単位) で割った値で、雑音がゼロの場合は相対丸め誤差を分母に使う。

Detect ordered subpixel edges in finite nonnegative gray, single-channel, RGB or
RGBA arrays, ignoring alpha. The principal normal and strength come from
the Sobel channel tensor (Di Zenzo, 1986). Set ``a`` to vary the threshold
``0.15 + 0.5*a`` relative to the image maximum. Responses at the level of
input roundoff and pixels with no unique normal are omitted. ``b`` is unused.
Fallback and warn policies clamp finite out-of-range knobs.
For resolved images, uniform gains from 1e-12 to 1e12 preserve the geometry
and uncertainty within floating-point roundoff. Strength uses input units.
Extreme gains can lose contrast to floating-point underflow or overflow.
A spatially affine field in every channel yields empty contours.
Smooth nonlinear gradients can still produce detections.

Estimate each edge's normal and location from a blurred step fitted across
nearby scans along its tangent. The tangent window shortens on bends.
Crowded edges, junctions, suspect saturation and large residuals relative to
noise keep the Sobel parabola. Windows that reach a rail need visible tapered
shoulders to establish the plateaus. Even an unclipped straight edge can use
the parabola when sharp sampling or quantisation hides a shoulder, or when
blur and noise make a single step indistinguishable from merged steps. A short
chain or a window cut by the frame can leave too few supported scans. A fitted
straight line yields one point per scan crossing.
The relative threshold can hide weak edges. High noise can yield spurious contours.

Use on isolated, high-contrast edges with smooth surroundings, such as
unclipped backlit silhouettes and straight machined edges. The held-out photos
were ordinary textured photographs and showed no improvement in fractional-shift
repeatability.

Returns XLD ``shape`` and ordered ``cs`` (row, column) with point-aligned lists
``direction``, ``strength``, ``snr``, ``refined``, and ``standard_error``.
``refined`` is true for a step-model position and false for the parabola.
``standard_error`` estimates normal-direction location error in pixels with
allowances for sampling, quantisation and model error. It is conditional on
detecting the intended edge. A point with unidentifiable uncertainty has
``NaN`` in this field, for example when clipping or a merged step makes the
edge location ambiguous. Directions are axial normals in
radians from +column toward +row, in [-π/2, π/2). Strength is the square
root of the largest eigenvalue of the mean channel tensor at the chosen
pixel. SNR divides this strength by the image noise estimate in Sobel
units (channel RMS of robust 2×2 contrast estimates, with a relative
roundoff floor). Textures and correlated noise can bias the estimate.
Chains shorter than three points are omitted.

``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
``reasons`` lists why an answer is undecided and is empty when nothing is left open.
``fullseye.explain_result(result, lang="en")`` puts it into words.

Raises:
    ValueError: Empty, invalid-shape, nonfinite or out-of-range input.
        空、形状不正、非有限、範囲外の画像。

## 詳しい使い方ガイド

- [gallery2d_contour_measure ファミリ ガイド](../guides/gallery2d_contour_measure.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
cfa_to_rgb 0.50 0.50
edges_color_sub_pix_dizenzo 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [colour_subpixel_edge](../../../../examples/colour_subpixel_edge.py) — `py -3.11 examples/colour_subpixel_edge.py`
- [gallery2d_contour_measure](../../../../examples/gallery2d_contour_measure.py) — `py -3.11 examples/gallery2d_contour_measure.py`

## 型が繋がる次の op(`contour` を入力に取れる)

[identity](../misc/identity.md) · [select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [count_contours](../features/count_contours.md) · [total_length](../features/total_length.md) · [select_contours_xld](select_contours_xld.md)

## 同カテゴリ(`contour`)

[select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [sk_find_contours](sk_find_contours.md) · [edges_sub_pix](edges_sub_pix.md) · [lines_gauss](lines_gauss.md) · [select_contours_xld](select_contours_xld.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
