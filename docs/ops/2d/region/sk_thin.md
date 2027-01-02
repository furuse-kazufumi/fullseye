---
op: sk_thin
dim: 2d
category: region
in: region
out: region
halcon: thinning
gpu: なし
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# thinning — 2D `region` op

- `thinning` の互換別名は `sk_thin`。

[`thinning`](thinning.md)

## 使い方

モルフォロジー的細線化(thinning)。sk_skeleton と似た 1 画素幅化だが、アルゴリズムが異なりヒット・オア・ミス変換ベースで、骨格の枝(スパー)が出にくい傾向がある。
