---
op: blob_select_at
dim: blob
category: select
in: labels2d
out: table
gpu: なし
examples: [click_select_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# blob_select_at — BLOB `select` op

- **データ種**: `labels2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.blob_select_at(labels: 'Any', *, x: 'float | None' = None, y: 'float | None' = None, row: 'float | None' = None, col: 'float | None' = None, tol: 'float' = 0.0, pick: 'Any' = 'smallest') -> 'dict'` (実装を直接呼ぶなら `import blob2d; blob2d.blob_select_at(labels: 'Any', *, x: 'float | None' = None, y: 'float | None' = None, row: 'float | None' = None, col: 'float | None' = None, tol: 'float' = 0.0, pick: 'Any' = 'smallest') -> 'dict'`、台帳から引くなら `opsblob.get("blob_select_at")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Choose the object of a label image that lies under a point, for example the one a person clicked.

A point on the background gives ``found=False`` and an empty mask: the nearest object is not guessed, unless *tol* allows a
distance.

Parameters
----------
labels : ndarray
    2-D integer label image, 0 = background (``blob_label``). A mask is refused; use :func:`region_select_at` for it.
x, y : float, optional
    The point: x = column, y = row, as in ``marked=x,y`` of a window. A whole number is the centre of a pixel.
row, col : float, optional
    The same point the other way round. Give one pair or the other, always by name, so that they cannot be mixed up.
    A point outside the picture is refused.
tol : float
    When the point is on the background, objects with a pixel at most this far away count too, the nearest one first.
pick : str or int
    Which of the matching ones is chosen: ``"smallest"``, ``"largest"``, ``"all"``, or its position in ``labels``, from 1.

Returns
-------
dict
    ``found``; ``labels``, the numbers of all that match, the smallest area first and the smaller number first among equals
    (with *tol*: the nearest first); ``chosen``, the list of the picked numbers, ready for ``blob_features(..., only=...)``;
    ``label``, the first of them (``None`` when there is none); ``mask``, a bool image of the picked ones; ``area``, its
    pixels; ``distance`` of ``label`` in pixels, 0 when the point is on it.

``blob_region(labels, label)`` cuts out the same mask when only the number is at hand. A label image holds one number per
pixel and cannot show objects that overlap: for those give a list of masks to :func:`region_select_at`.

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

[blob_select](blob_select.md) · [blob_select_largest](blob_select_largest.md) · [region_select_at](region_select_at.md) · [blob_select_in](blob_select_in.md) · [region_select_in](region_select_in.md) · [object_select](object_select.md) · [object_suggest](object_suggest.md)

---
*Provenance: blob2d.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
