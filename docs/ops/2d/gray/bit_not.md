---
op: bit_not
dim: 2d
category: gray
in: image
out: image
halcon: bit_not
gpu: あり(bit_not)
examples: [gallery2d_gray_arith]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# invert_image — 2D `gray` op

- `invert_image` の互換別名は `bit_not`。

[`invert_image`](invert_image.md)

## 使い方

階調の反転（ネガポジ反転）。実装は ``1 - x``（[0,1] の連続値としての反転）で、a, b は未使用。
