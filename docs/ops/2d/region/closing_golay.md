---
op: closing_golay
dim: 2d
category: region
in: region
out: region
halcon: closing_golay
gpu: 鎖の中だけ(許可リスト)
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# closing_circle — 2D `region` op

- `closing_circle` の互換別名は `closing_golay`。

[`closing_circle`](closing_circle.md)

## 使い方

円形構造要素（disk, 半径 ``_rad(a)``=1〜4）による二値クロージング（closing、膨張の後に収縮）。小さな穴やくびれを埋める。b は未使用。
