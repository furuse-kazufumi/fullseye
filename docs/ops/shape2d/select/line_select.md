---
op: line_select
dim: shape2d
category: select
in: matrix
out: table
gpu: なし
examples: [select_contours_and_lines]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# line_select — SHAPE2D `select` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.line_select(segments: 'Any', condition: 'Any', *, missing: 'str' = 'drop', spacing: 'float' = 1.0) -> 'dict'` (実装を直接呼ぶなら `import contourfeat; contourfeat.line_select(segments: 'Any', condition: 'Any', *, missing: 'str' = 'drop', spacing: 'float' = 1.0) -> 'dict'`、台帳から引くなら `opsshape2d.get("line_select")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Select line segments by length, direction or position, for example ``"length > 40 and angle_deg in [80, 100]"``.

Parameters
----------
segments : array (N, 4)
    One segment per row: ``(row1, col1, row2, col2)``; or the answer of an earlier call.
condition : str
    A condition on the names of :data:`LINE_ITEMS`, in the language of :mod:`selectcond`: ``"top(length, 10)"``
    are the ten longest, ``"angle_deg in [-5, 5]"`` the horizontal ones (directions repeat after 180: ``[80, 100]`` is around the vertical).
missing : str
    ``"drop"`` (default), ``"keep"`` or ``"error"``, as in :func:`contour_select`.
spacing : float
    Size of a pixel, as in :func:`line_features`.

Returns
-------
dict
    ``segments`` (K, 4), ``index`` (the number of each one in the first list), ``dropped``, ``undecided``,
    ``reasons`` (one text per entry of ``dropped``), ``notes`` and ``condition``.
    An empty input (``segments`` with no rows) returns an empty selection
    (reason: an image without any is an ordinary case).

Examples
--------
    >>> r = line_select([(0, 0, 3, 4), (10, 5, 10, 25), (0, 0, 9, 0)], "top(length, 2)")
    >>> r["index"].tolist()
    [1, 2]

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_contours_and_lines](../../../../examples/select_contours_and_lines.py) — `py -3.11 examples/select_contours_and_lines.py`

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](select_rows.md) · [group_kmeans](../group/group_kmeans.md) · [group_density](../group/group_density.md) · [group_mixture](../group/group_mixture.md) · [group_count](../group/group_count.md) · [group_assign](../group/group_assign.md)

## 同カテゴリ(`select`)

[contour_features](contour_features.md) · [contour_select](contour_select.md) · [line_features](line_features.md) · [line_parallel_pairs](line_parallel_pairs.md) · [select_rows](select_rows.md)

---
*Provenance: contourfeat.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
