---
op: edges_sub_pix_step
dim: 2d
category: contour
in: image
out: contour
gpu: なし
examples: [gray_subpixel_step]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.0  # fullseye lib version this note was generated for
---

# edges_sub_pix_step — 2D `contour` op

- **データ種**: `image` → `contour`
- **呼び出し**: `fullseye.apply(img, "edges_sub_pix_step", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

グレー画像の段差を局所の法線方向にサブピクセル精度で測る。

有限な非負の 2 次元グレー画像から XLD を返す。``a`` は最大強度に
対するしきい値 ``0.15 + 0.5*a`` を決める。``b`` は未使用。接線に沿う走査線を
まとめて段差を推定し、段差を支持できない場合は Sobel 強度の放物線補間を使う。
飽和していない直線でも、急峻な段差や量子化で裾が見えない場合、ぼけと雑音で段差の
融合と区別できない場合、画像枠付近などで有効な走査線が足りない場合は放物線補間を使う。
``direction``、``strength``、``snr``、``refined``、``standard_error`` と
適する画像とゲインの条件は ``edges_color_sub_pix_dizenzo`` と同じ。
飽和していない逆光のシルエットや加工品の直線端に向く。模様のある普通の保留写真では
サブピクセルの移動再現性は改善しなかった。

Extract XLD contours from a finite nonnegative two-dimensional gray image.
``a`` sets the relative Sobel threshold ``0.15 + 0.5*a`` and ``b`` is unused.
The shared local fit pools neighboring scans along the tangent to estimate
the normal and step location. Profiles with competing edges or insufficient
support can fall back to the Sobel parabola. An unclipped straight edge can
also fall back when sharp sampling or quantisation hides a shoulder, when a
broad noisy profile could be a merged step, or when too few scans support the
fit, such as near the frame. The gain range, point metadata and image suitability
follow ``edges_color_sub_pix_dizenzo``. The standard error is in pixels along
the normal. It is NaN when the data cannot support an estimate.

Suitable for unclipped backlit silhouettes and straight machined edges.
Held-out ordinary textured photographs showed no improvement in fractional-shift
repeatability.

どちらを使うか: 物の形をたどる時や模様のある写真は ``edges_sub_pix``(速い)。飽和していない段差の位置を
点ごとの標準誤差つきで求める時はこの op。
Which to use: take ``edges_sub_pix`` (faster) to trace shapes and for textured photographs, and this
operator for the position of an unclipped step with a standard error at each point.

``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
``reasons`` lists why an answer is undecided and is empty when nothing is left open.
``fullseye.explain_result(result, lang="en")`` puts it into words.

Raises:
    ValueError: Empty, invalid-shape, nonfinite or out-of-range input.
        空、形状不正、非有限、範囲外の画像。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gray_subpixel_step](../../../../examples/gray_subpixel_step.py) — `py -3.11 examples/gray_subpixel_step.py`

## 型が繋がる次の op(`contour` を入力に取れる)

[identity](../misc/identity.md) · [select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [count_contours](../features/count_contours.md) · [total_length](../features/total_length.md) · [select_contours_xld](select_contours_xld.md)

## 同カテゴリ(`contour`)

[select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [sk_find_contours](sk_find_contours.md) · [edges_sub_pix](edges_sub_pix.md) · [lines_gauss](lines_gauss.md) · [select_contours_xld](select_contours_xld.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
