---
op: shape_trans
dim: 2d
category: region
in: region
out: region
halcon: shape_trans
gpu: なし
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# convex_fill_mask — 2D `region` op

- `convex_fill_mask` の互換別名は `shape_trans`。

[`convex_fill_mask`](sk_convex.md)

## 使い方

領域の凸包(``skimage.morphology.convex_hull_image``)を返す。HALCON の ``shape_trans``（Transform the shape of a region.）は本来 convex/ rectangle1/ellipse など複数の変形モードを ``Type`` 引数で選べる演算子 だが、この代役では凸包 1 種類に固定している(近似の限界)。
