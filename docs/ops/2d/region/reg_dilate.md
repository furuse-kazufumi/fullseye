---
op: reg_dilate
dim: 2d
category: region
in: region
out: region
halcon: dilation_circle
gpu: あり(reg_dilate)
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# dilation_seq — 2D `region` op

- `dilation_seq` の互換別名は `reg_dilate`。

[`dilation_seq`](dilation_seq.md)

## 使い方

領域（region）の二値膨張。HALCON の ``dilation_circle``（Dilate a region with a circular structuring element.）に相当。
