---
op: thinning_seq
dim: 2d
category: region
in: region
out: region
halcon: thinning_seq
gpu: なし
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# thinning — 2D `region` op

- `thinning` の互換別名は `thinning_seq`。

[`thinning`](thinning.md)

## 使い方

領域を細線化する。実装は thinning_golay と同一（skimage の ``thin``、収束するまで反復する Guo–Hall 型細線化）で、a, b は未使用。
