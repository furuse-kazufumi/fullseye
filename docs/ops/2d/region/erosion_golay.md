---
op: erosion_golay
dim: 2d
category: region
in: region
out: region
halcon: erosion_golay
gpu: あり(erosion_golay)
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# erosion_circle — 2D `region` op

- `erosion_circle` の互換別名は `erosion_golay`。

[`erosion_circle`](erosion_circle.md)

## 使い方

円形構造要素（disk, 半径 ``_rad(a)``=1〜4）による二値の収縮（erosion）。b は未使用。
