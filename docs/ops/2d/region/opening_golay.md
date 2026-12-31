---
op: opening_golay
dim: 2d
category: region
in: region
out: region
halcon: opening_golay
gpu: あり(opening_golay)
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# opening_circle — 2D `region` op

- `opening_circle` の互換別名は `opening_golay`。

[`opening_circle`](opening_circle.md)

## 使い方

円形構造要素（disk, 半径 ``_rad(a)``=1〜4）による二値オープニング（opening、収縮の後に膨張）。小さな突起や孤立点を除去する。b は未使用。
