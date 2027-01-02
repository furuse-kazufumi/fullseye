---
op: gen_region_polygon_xld
dim: 2d
category: contour
in: contour
out: region
halcon: gen_region_polygon_xld
gpu: なし
examples: [gallery2d_contour_measure]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# gen_region_contour_xld — 2D `contour` op

- `gen_region_contour_xld` の互換別名は `gen_region_polygon_xld`。

[`gen_region_contour_xld`](gen_region_contour_xld.md)

## 使い方

XLD 輪郭（多角形の頂点列）を region（画素マスク）へ変換する。輪郭点を最近傍画素に打点したのち、``1+2a`` 回の二値膨張（dilation）で線を太らせて連結させる。b は未使用。
