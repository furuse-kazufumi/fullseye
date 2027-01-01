---
op: thinning_golay
dim: 2d
category: region
in: region
out: region
halcon: thinning_golay
gpu: なし
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# thinning — 2D `region` op

- `thinning` の互換別名は `thinning_golay`。

[`thinning`](thinning.md)

## 使い方

領域を細線化する。実装は skimage の ``thin``（Guo–Hall 型の反復細線化）で完全に 1 画素幅になるまで繰り返し、a, b は未使用。
