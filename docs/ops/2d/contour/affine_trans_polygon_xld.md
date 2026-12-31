---
op: affine_trans_polygon_xld
dim: 2d
category: contour
in: contour
out: contour
halcon: affine_trans_polygon_xld
gpu: なし
examples: [gallery2d_contour_measure]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# affine_trans_contour_xld — 2D `contour` op

- `affine_trans_contour_xld` の互換別名は `affine_trans_polygon_xld`。

[`affine_trans_contour_xld`](affine_trans_contour_xld.md)

## 使い方

XLD 輪郭（多角形/曲線の頂点列）にアフィン回転を掛ける。画像中心を基準に角度 ``-20°+40a`` で回転させる（せん断・平行移動は行わない、回転のみの部分アフィン）。b は未使用。
