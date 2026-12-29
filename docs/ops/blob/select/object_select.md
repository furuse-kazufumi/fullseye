---
op: object_select
dim: blob
category: select
in: labels2d
out: table
gpu: なし
examples: [object_table_select]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# object_select — BLOB `select` op

- **データ種**: `labels2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.object_select(regions: 'Any', where: 'str | dict', image: 'Any' = None, features: 'str | list[str] | None' = None, spacing: 'Any' = None, only: 'Any' = None, sort: 'str | None' = None, pattern: 'Any' = None, renumber: 'bool' = False, reasons: 'int' = 100) -> 'dict'` (実装を直接呼ぶなら `import objtable; objtable.object_select(regions: 'Any', where: 'str | dict', image: 'Any' = None, features: 'str | list[str] | None' = None, spacing: 'Any' = None, only: 'Any' = None, sort: 'str | None' = None, pattern: 'Any' = None, renumber: 'bool' = False, reasons: 'int' = 100) -> 'dict'`、台帳から引くなら `opsblob.get("object_select")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Keep the regions that satisfy a condition on any of their features, such as ``"area > 200 and circularity > 0.8"``.

What HALCON's ``select_shape``, ``select_gray``, ``select_shape_std`` and ``select_shape_proto`` do, in one place: every feature of
shape, grey value, colour and texture, ranges, and / or / not, the n largest, the most similar, in 2-D and 3-D.

Parameters
----------
regions, image, spacing, only, pattern
    As in :func:`object_table`: a label image, a label volume or a list of regions that may overlap.
where : str or mapping
    The condition over the items of :func:`object_items`: ``< <= > >= == !=``, ``area in [100, 500]``, ``not in``, ``and``, ``or``,
    ``not``, parentheses; ``area > 50 then top(circularity, 3)`` for the three best among those left; ``nearest(7, 5, area, major)`` for
    the five most similar to region number 7, ``like(7, 10%, area)`` for those within 10 %; ``not outlier(area, 5)``. A mapping
    ``{"area": (200, None)}`` asks for every range. The text is read by a small parser, never run as code. HALCON's ``row1``,
    ``row2``, ``column1``, ``column2`` and ``column`` are understood as ``row_min``, ``row_max``, ``col_min``, ``col_max``, ``col``.
features : str or list, optional
    Items to show in ``table`` besides ``area`` and those in the condition.
sort : str, optional
    Order of the rows of the table and of ``labels``: ``"-area"`` = largest first. Default by number.
renumber : bool
    Give the kept regions the numbers 1, 2, 3 ... in this order. ``labels`` still holds the old numbers in the same order.
reasons : int
    For so many of the dropped regions the reason is put into words.

Returns
-------
dict
    ``found``, ``labels`` (numbers of the kept regions, also as ``chosen`` for ``only=``), ``dropped`` (all others), ``undecided`` (those
    among the dropped that went because a value is missing, a single pixel has no roundness), ``reasons`` (number to words),
    ``regions`` (the kept ones in the form of the input: label image with the others 0, or list of masks), ``table`` (rows of the kept
    ones), ``condition`` (as it was understood) and ``notes``. When nothing is kept ``found`` is False and ``notes`` says so.

Notes
-----
Only the items in the condition are computed, the cheap ones first and the dear ones for the regions that are left; the
answer does not depend on it. Empty input (``regions`` with 0 regions) returns ``found=False`` (reason: nothing to choose from).
The older ops ``blob_select`` and ``select_shape`` ask for one item at a time.

Examples
--------
>>> import numpy as np
>>> lab = np.zeros((40, 60), np.int32); lab[5:25, 5:15] = 1; lab[5:15, 30:40] = 2; lab[30, 30] = 5
>>> r = object_select(lab, "area > 50 and ratio < 1.5")
>>> r["labels"].tolist(), r["dropped"].tolist()
([2], [1, 5])
>>> r["reasons"][1]
'ratio = 2 (asked: ratio < 1.5)'

## 詳しい使い方ガイド

- [blob_analysis ファミリ ガイド](../guides/blob_analysis.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [object_table_select](../../../../examples/object_table_select.py) — `py -3.11 examples/object_table_select.py`

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`select`)

[blob_select](blob_select.md) · [blob_select_largest](blob_select_largest.md) · [blob_select_at](blob_select_at.md) · [region_select_at](region_select_at.md) · [blob_select_in](blob_select_in.md) · [region_select_in](region_select_in.md) · [object_suggest](object_suggest.md)

---
*Provenance: objtable.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
