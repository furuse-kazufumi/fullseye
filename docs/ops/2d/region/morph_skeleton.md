---
op: morph_skeleton
dim: 2d
category: region
in: region
out: region
halcon: morph_skeleton
gpu: なし
examples: [gallery2d_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# skeleton — 2D `region` op

- `skeleton` の互換別名は `morph_skeleton`。

[`skeleton`](skeleton.md)

## 使い方

領域の骨格線（スケルトン）を抽出する。実装は skimage の ``skeletonize``（Zhang–Suen 型の反復細線化アルゴリズム）で、a, b は未使用。
