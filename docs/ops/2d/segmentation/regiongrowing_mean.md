---
op: regiongrowing_mean
dim: 2d
category: segmentation
in: image
out: region
halcon: regiongrowing_mean
gpu: なし
examples: [gallery2d_segmentation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# regiongrowing — 2D `segmentation` op

- `regiongrowing` の互換別名は `regiongrowing_mean`。

[`regiongrowing`](regiongrowing.md)

## 使い方

実装は ``regiongrowing`` と同一(しきい値によるシード生成+膨張)。 HALCON の ``regiongrowing_mean``（Perform a region growing using mean gray values.）は本来、各領域の平均輝度との近さを基準に成長させる演算子だが、 この代役では平均輝度による判定を行わず ``regiongrowing`` と同じ処理を 返す(近似の限界)。
