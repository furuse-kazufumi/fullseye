---
op: nonmax_suppression_amp
dim: 2d
category: segmentation
in: image
out: region
halcon: nonmax_suppression_amp
gpu: なし
examples: [gallery2d_segmentation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# local_max — 2D `segmentation` op

- `local_max` の互換別名は `nonmax_suppression_amp`。

[`local_max`](local_max.md)

## 使い方

極大点（ローカルマキシマム）を抽出する非極大値抑制。窓内最大値と一致し、かつ閾値 ``0.3+0.4b`` を超える画素だけを前景として残す。a が窓サイズを 3/5/7/9 に振る。
