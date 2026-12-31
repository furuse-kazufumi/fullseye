---
op: dual_rank
dim: 2d
category: rank
in: image
out: image
halcon: dual_rank
gpu: あり(dual_rank)
examples: [gallery2d_smoothing_rank]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# rank_image — 2D `rank` op

- `rank_image` の互換別名は `dual_rank`。

[`rank_image`](rank_image.md)

## 使い方

パーセンタイル（順位統計）フィルタ。窓内画素を昇順に並べ、b で指定した百分位（5〜95%、``rank_image``/``rank_rect`` と同じ ``_sh_rank`` の ``rank`` 分岐）の値を返す。a が窓サイズを 3/5/7/9 に振る。
