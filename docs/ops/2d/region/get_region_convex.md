---
op: get_region_convex
dim: 2d
category: region
in: region
out: region
halcon: get_region_convex
gpu: なし
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# convex_fill_mask — 2D `region` op

- `convex_fill_mask` の互換別名は `get_region_convex`。

[`convex_fill_mask`](sk_convex.md)

## 使い方

領域の凸包（convex hull）を塗りつぶした領域として返す（``skimage.morphology.convex_hull_image``）。a, b は未使用。``shape_trans``（凸包への形状変換 seed op）と同じ実装。
