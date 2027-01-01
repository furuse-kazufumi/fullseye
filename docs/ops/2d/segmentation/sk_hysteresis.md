---
op: sk_hysteresis
dim: 2d
category: segmentation
in: image
out: region
halcon: hysteresis_threshold
gpu: なし
examples: [gallery2d_segmentation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# hysteresis_threshold — 2D `segmentation` op

- `hysteresis_threshold` の互換別名は `sk_hysteresis`。

[`hysteresis_threshold`](hysteresis_threshold.md)

## 使い方

ヒステリシスしきい値処理。2 段のしきい値を使い、高い方を超える画素をまず確定させ、低い方を超えつつ確定画素と連結している画素も追加で採用する —— Canny のエッジ連結ステップと同じ考え方を汎用の応答画像に適用したもの。
