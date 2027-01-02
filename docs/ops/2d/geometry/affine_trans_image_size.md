---
op: affine_trans_image_size
dim: 2d
category: geometry
in: image
out: image
halcon: affine_trans_image_size
gpu: あり(affine_trans_image_size)
examples: [gallery2d_geometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# affine_trans_image — 2D `geometry` op

- `affine_trans_image` の互換別名は `affine_trans_image_size`。

[`affine_trans_image`](affine_trans_image.md)

## 使い方

アフィン変換（回転+シアー）を画像に掛ける。実装は ``affine_trans_image`` と同じ ``_sh_geom`` の ``affine`` 分岐を共有しており、a で回転角を -20°〜+20° に、b でシアー量を振る。枠外は鏡映（reflect）で埋める。
