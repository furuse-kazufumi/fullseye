---
op: polar_trans_image_ext
dim: 2d
category: geometry
in: image
out: image
halcon: polar_trans_image_ext
gpu: なし
examples: [gallery2d_geometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# polar_trans_image — 2D `geometry` op

- `polar_trans_image` の互換別名は `polar_trans_image_ext`。

[`polar_trans_image`](polar_trans_image.md)

## 使い方

画像全体を極座標表現（行 = 角度、画面上で時計回り。列 = 半径）へ変換する（``cv2.warpPolar``、順方向・線形補間）。中心は画像中心固定、半径の最大値は ``min(h,w)/2``。a, b は未使用（同じ ``_sh_geom`` の ``polar`` 分岐を ``polar_trans_image`` と共有）。
