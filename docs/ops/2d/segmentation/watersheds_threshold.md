---
op: watersheds_threshold
dim: 2d
category: segmentation
in: image
out: region
halcon: watersheds_threshold
gpu: なし
examples: [gallery2d_segmentation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# watersheds — 2D `segmentation` op

- `watersheds` の互換別名は `watersheds_threshold`。

[`watersheds`](watersheds.md)

## 使い方

実装は ``watersheds`` と同一(``kind: "watershed"``)。HALCON の ``watersheds_threshold``（Extract watershed basins from an image using a threshold.）は本来、隣接する集水域を統合する深さのしきい値を持つ演算子 だが、この代役では統合しきい値を実装せず ``watersheds`` と同じ結果を返す (近似の限界)。
