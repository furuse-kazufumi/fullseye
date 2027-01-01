---
op: pouring
dim: 2d
category: segmentation
in: image
out: region
halcon: pouring
gpu: なし
examples: [gallery2d_segmentation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# watersheds — 2D `segmentation` op

- `watersheds` の互換別名は `pouring`。

[`watersheds`](watersheds.md)

## 使い方

分水嶺法（watershed）による領域分割の境界抽出。勾配画像（Sobel 振幅）を地形とみなし、暗い領域（``x < 0.2+0.3a``）を種（マーカー）として分水嶺を計算、``skimage.segmentation.find_boundaries`` で境界を前景として返す。b は未使用。
