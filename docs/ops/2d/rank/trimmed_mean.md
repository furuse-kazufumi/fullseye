---
op: trimmed_mean
dim: 2d
category: rank
in: image
out: image
halcon: trimmed_mean
gpu: あり(許可リスト)
examples: [gallery2d_smoothing_rank]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# percentile_midpoint — 2D `rank` op

- `percentile_midpoint` の互換別名は `trimmed_mean`。

[`percentile_midpoint`](mean_sp.md)

## 使い方

20 パーセンタイルと 80 パーセンタイルのフィルタ結果の平均を返すことで トリム平均を近似する。外れ値(最小・最大側)の影響を除いた平均に近い値になる が、真の「中央 60% を平均する」トリム平均とは計算方法が異なる近似である点に 注意。HALCON の ``trimmed_mean``（Smooth an image with an arbitrary rank mask.）の代役。
