---
op: lines_facet
dim: 2d
category: contour
in: image
out: contour
halcon: lines_facet
gpu: なし
examples: [gallery2d_contour_measure]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# lines_gauss — 2D `contour` op

- `lines_gauss` の互換別名は `lines_facet`。

[`lines_gauss`](lines_gauss.md)

## 使い方

線状構造（リッジ）を検出して輪郭（XLD contour）として返す。実装は Frangi フィルタ（``skimage.filters.frangi``、多スケール σ=1..3 のリッジ強調）で線らしさを求め、閾値 ``0.1+0.4a`` を超える連結成分の画素座標をそのまま輪郭点列として出力する。b は未使用。
