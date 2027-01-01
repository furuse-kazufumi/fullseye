---
op: sk_find_contours
dim: 2d
category: contour
in: image
out: contour
gpu: なし
examples: [gallery2d_bridge, gallery2d_contour_measure, poc_cloth_towel_corners_synth]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# threshold_sub_pix — 2D `contour` op

- `threshold_sub_pix` の互換別名は `sk_find_contours`。

[`threshold_sub_pix`](threshold_sub_pix.md)

## 使い方

等高線抽出(marching squares)。グレースケール画像上で指定したレベル値と交差する曲線を辿り、サブピクセル精度の輪郭座標列の集合として返す —— 二値画像の外周だけでなく、連続値の等高線も扱える点が二値輪郭抽出と違う。
