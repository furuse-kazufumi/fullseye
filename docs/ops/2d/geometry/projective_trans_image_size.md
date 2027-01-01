---
op: projective_trans_image_size
dim: 2d
category: geometry
in: image
out: image
halcon: projective_trans_image_size
gpu: なし
examples: [gallery2d_geometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# projective_trans_image — 2D `geometry` op

- `projective_trans_image` の互換別名は `projective_trans_image_size`。

[`projective_trans_image`](projective_trans_image.md)

## 使い方

実装は ``projective_trans_image`` と同一(``kind: "projective"``)。 名前は出力サイズを指定できることを示唆するが、このバックエンドでは 出力キャンバスサイズは変更されず、``projective_trans_image`` と全く同じ 台形歪みを返す(近似の限界、サイズ変更機能は再現されていない)。HALCON の ``projective_trans_image_size``（Apply a projective transformation to an image and specify the output image size.）の代役。
