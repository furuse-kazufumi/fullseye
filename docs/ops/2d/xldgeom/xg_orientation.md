---
op: xg_orientation
dim: 2d
category: xldgeom
in: contour
out: feature
halcon: orientation_points_xld
gpu: なし
examples: [gallery2d_geometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# xg_orientation — 2D `xldgeom` op

- **データ種**: `contour` → `feature`
- **呼び出し**: `fullseye.apply(img, "xg_orientation", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `orientation_points_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![xg_orientation: input → output](../../_fig/xg_orientation.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![xg_orientation: stages](../../_fig/xg_orientation.chain.jpg)

## 使い方

Principal-axis orientation in degrees, folded to [0,180) and /180 scaled.

Angle is measured from the +x (column) axis; multiply the result by 180 to
recover degrees. Line orientation is defined mod 180, so a line at theta and
theta+180 map to the same value.

Direction (2026-11-03, stated explicitly): the angle is ``atan2(d_row, d_col)`` in
image coordinates with rows pointing DOWN, i.e. it turns **clockwise on screen**.
A line turned theta counter-clockwise on screen returns ``(180 - theta) / 180``
(a line through (0, 0) and (10, 10) — down-right on screen — returns 0.25). This
is the opposite sense to HALCON (``orientation_points_xld`` / ``orientation_xld``
/ ``orientation_region`` measure counter-clockwise on screen, "mathematically
positive"); ``orientation_xld`` and ``orientation_region`` here follow HALCON.
A sampled angle can be returned with a warning if the direction is unresolved.
Fewer than two points return a zero placeholder with a warning.
主軸を区別できないときは計測角に知らせを添える。二点未満では代わりに 0 を返す。

Discontinuity (inherent, documented): a line orientation lives on a circle of
180 degrees, and this op unrolls it to [0, 1), so the wrap sits at HORIZONTAL —
a line tilted +0.001 deg returns ~0.0 while -0.001 deg returns ~0.9999. Any
single-scalar unrolling has a seam somewhere; callers that need continuity
across horizontal should compare orientations on the doubled angle
(cos 2*theta, sin 2*theta) or take the difference mod 1. The closing point of a
closed contour is not double-counted in the PCA.

## 詳しい使い方ガイド

- [gallery2d_geometry ファミリ ガイド](../guides/gallery2d_geometry.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
threshold 0.50 0.50
sk_find_contours 0.50 0.50
xg_orientation 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_geometry](../../../../examples/gallery2d_geometry.py) — `py -3.11 examples/gallery2d_geometry.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`xldgeom`)

[xg_moments](xg_moments.md) · [xg_area_center](xg_area_center.md) · [xg_eccentricity](xg_eccentricity.md) · [xg_elliptic_axis](xg_elliptic_axis.md) · [xg_height_width_ratio](xg_height_width_ratio.md) · [xg_regress_contours](xg_regress_contours.md) · [xg_clip_contours](xg_clip_contours.md) · [xg_gen_polygons](xg_gen_polygons.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
