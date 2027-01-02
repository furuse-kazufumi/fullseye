---
op: fill_holes
dim: 2d
category: region
in: region
out: region
halcon: fill_up
gpu: あり(fill_holes)
examples: [click_select_region, gallery2d_region, object_table_select, poc_cell_counting, poc_document_scan, poc_leaf_disease_area, poc_mesh_quality_repair, poc_mixed_case_depalletizing, poc_real_coin_metrology, poc_real_sem_metal_layer, poc_symmetry_restoration]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# fill_up — 2D `region` op

- `fill_up` の互換別名は `fill_holes`。

[`fill_up`](fill_up.md)

## 使い方

領域内の穴埋め。HALCON の ``fill_up``（Fill up holes in regions.）に相当。
