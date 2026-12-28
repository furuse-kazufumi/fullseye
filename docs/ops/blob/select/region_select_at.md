---
op: region_select_at
dim: blob
category: select
in: mask
out: table
gpu: なし
examples: [click_select_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# region_select_at — BLOB `select` op

- **データ種**: `mask` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.region_select_at(region: 'Any', *, x: 'float | None' = None, y: 'float | None' = None, row: 'float | None' = None, col: 'float | None' = None, tol: 'float' = 0.0, pick: 'Any' = 'smallest', connectivity: 'int' = 8) -> 'dict'` (実装を直接呼ぶなら `import blob2d; blob2d.region_select_at(region: 'Any', *, x: 'float | None' = None, y: 'float | None' = None, row: 'float | None' = None, col: 'float | None' = None, tol: 'float' = 0.0, pick: 'Any' = 'smallest', connectivity: 'int' = 8) -> 'dict'`、台帳から引くなら `opsblob.get("region_select_at")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Choose the region that lies under a point, for example the one a person clicked, from a mask or a list of regions that may overlap.

One mask is taken apart into its connected parts. In a list the regions keep their places as numbers, from 1, and may overlap:
``labels`` names all that contain the point and the smallest is chosen, which is the inner one of nested regions.
A point on none of them gives ``found=False`` and an empty mask: the nearest is not guessed, unless *tol* allows a distance.

Parameters
----------
region : ndarray, list or realrun.RunFamily
    2-D mask, as for ``blob_label``; or a list of masks of one size, an ``(N, H, W)`` bool array or a region family.
x, y : float, optional
    The point: x = column, y = row, as in ``marked=x,y`` of a window. A whole number is the centre of a pixel.
row, col : float, optional
    The same point the other way round. Give one pair or the other, always by name, so that they cannot be mixed up.
    A point outside the picture is refused.
tol : float
    When the point is on the background, parts with a pixel at most this far away count too, the nearest one first.
pick : str or int
    Which of the matching ones is chosen: ``"smallest"``, ``"largest"``, ``"all"``, or its position in ``labels``, from 1.
connectivity : int
    For one mask. 8: pixels that touch at a corner belong together; 4: only along an edge.

Returns
-------
dict
    ``found``; ``labels``, the numbers of all that match, the smallest area first and the smaller number first among equals
    (with *tol*: the nearest first); ``chosen``, the list of the picked numbers, ready for ``blob_features(..., only=...)``;
    ``label``, the first of them (``None`` when there is none); ``mask``, a bool image of the picked ones; ``area``, its
    pixels; ``distance`` of ``label`` in pixels, 0 when the point is on it.
    The number is that of ``blob_label(region, connectivity)``, or the place in the list from 1.

``r3_select_region_point`` does the same for a pipeline, with the point as fractions 0..1 of the image (a = row, b = column)
and an empty region when nothing is hit. To make a label image of overlapping regions use ``realrun.to_labels``: it refuses an
overlap unless ``overlap="first"`` or ``"last"`` says which region keeps the shared pixels.

## 詳しい使い方ガイド

- [blob_analysis ファミリ ガイド](../guides/blob_analysis.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [click_select_region](../../../../examples/click_select_region.py) — `py -3.11 examples/click_select_region.py`

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`select`)

[blob_select](blob_select.md) · [blob_select_largest](blob_select_largest.md) · [blob_select_at](blob_select_at.md) · [blob_select_in](blob_select_in.md) · [region_select_in](region_select_in.md) · [object_select](object_select.md) · [object_suggest](object_suggest.md)

---
*Provenance: blob2d.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
