---
op: remove_noise_region
dim: 2d
category: region
in: region
out: region
halcon: remove_noise_region
gpu: あり(remove_noise_region)
examples: [find_ops_by_meaning, gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# opening_circle — 2D `region` op

- `opening_circle` の互換別名は `remove_noise_region`。

[`opening_circle`](opening_circle.md)

## 使い方

円形構造要素（半径 ``_rad(a)``=1〜4）による二値オープニング（opening、収縮の後に膨張）で、孤立した小さな点状ノイズを除去する。b は未使用。
