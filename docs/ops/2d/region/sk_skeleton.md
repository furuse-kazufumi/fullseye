---
op: sk_skeleton
dim: 2d
category: region
in: region
out: region
halcon: skeleton
gpu: なし
examples: [gallery2d_region, poc_solar_el_inspection]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# skeleton — 2D `region` op

- `skeleton` の互換別名は `sk_skeleton`。

[`skeleton`](skeleton.md)

## 使い方

領域の骨格化(skeletonization)。前景領域をトポロジー(連結関係・穴の数)を保ったまま 1 画素幅の線に細める。
