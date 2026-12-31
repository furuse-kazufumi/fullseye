---
op: connect_and_holes
dim: 2d
category: features
in: region
out: feature
halcon: connect_and_holes
gpu: 鎖の中だけ(lbl_connect_and_holes)
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# count_obj — 2D `features` op

- `count_obj` の互換別名は `connect_and_holes`。

[`count_obj`](count_obj.md)

## 使い方

領域の連結成分数を数える（8 連結、``count_obj`` と同じ ``_sh_region_feat`` の ``count`` 分岐）。a, b は未使用。
