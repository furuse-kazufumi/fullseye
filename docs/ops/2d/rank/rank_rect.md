---
op: rank_rect
dim: 2d
category: rank
in: image
out: image
halcon: rank_rect
gpu: あり(rank_rect)
examples: [gallery2d_smoothing_rank]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# rank_image — 2D `rank` op

- `rank_image` の互換別名は `rank_rect`。

[`rank_image`](rank_image.md)

## 使い方

実装は ``rank_image`` と同一(``kind: "rank"``、正方窓のパーセンタイル フィルタ)。HALCON では ``rank_image``(任意マスク)と ``rank_rect``(矩形 マスク限定)は別演算子だが、この代役ではどちらも同じ正方窓実装を指す。 HALCON の ``rank_rect``（Compute a rank filter with rectangular masks.） の代役。
