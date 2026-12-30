---
op: reg_erode
dim: 2d
category: region
in: region
out: region
halcon: erosion_circle
gpu: あり(reg_erode)
examples: [degenerate_inputs, gallery2d_region, poc_colocalization_crosstalk, poc_leaf_disease_area]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# erosion_seq — 2D `region` op

- `erosion_seq` の互換別名は `reg_erode`。

[`erosion_seq`](erosion_seq.md)

## 使い方

領域（region）の二値侵食。HALCON の ``erosion_circle``（Erode a region with a circular structuring element.）に相当。
