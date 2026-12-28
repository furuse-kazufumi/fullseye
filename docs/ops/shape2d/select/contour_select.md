---
op: contour_select
dim: shape2d
category: select
in: contour
out: contour
gpu: なし
examples: [select_contours_and_lines]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# contour_select — SHAPE2D `select` op

- **データ種**: `contour` → `contour`
- **呼び出し**: `import fullseye as fs; fs.ledger.contour_select(contour: 'dict', condition: 'Any', *, missing: 'str' = 'drop', spacing: 'float' = 1.0, close_gap: 'float' = 0.0) -> 'dict'` (実装を直接呼ぶなら `import contourfeat; contourfeat.contour_select(contour: 'dict', condition: 'Any', *, missing: 'str' = 'drop', spacing: 'float' = 1.0, close_gap: 'float' = 0.0) -> 'dict'`、台帳から引くなら `opsshape2d.get("contour_select")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Select contours by conditions on their features, for example ``"closed and circularity > 0.8"``.

Parameters
----------
contour : dict
    XLD contours ``{"shape": (H, W), "cs": [(N, 2) arrays of (row, col), ...]}``.
condition : str
    A condition on the names of :data:`CONTOUR_ITEMS`: ``"length > 50 and line_rms < 0.5"``,
    ``"line_angle_deg in [-10, 10]"`` (nearly level; directions repeat after 180), ``"top(area, 3)"``,
    ``"not outlier(circle_rms, 5)"``. The language is described in :mod:`selectcond`. Only the features that it
    names are computed. ``row1, row2, column1, column2`` are taken for ``row_min, row_max, col_min, col_max``.
missing : str
    A contour without a value that the condition needs is dropped (``"drop"``, default), kept (``"keep"``) or
    refused (``"error"``); it is listed in ``undecided`` in any case.
spacing, close_gap : float
    As in :func:`contour_features`.

Returns
-------
dict
    A contour list with the selected contours (``shape``, ``cs``) that goes on into every contour op, and with it
    ``index`` (the number of each one in the input), ``dropped``, ``undecided``, ``reasons`` (one text per entry
    of ``dropped``), ``notes`` and ``condition``. When the input is itself a selection, the numbers are still
    those of the first list. Nothing selected gives an empty ``cs``.
    No contours in the input is an ordinary case, not an error.

Examples
--------
    >>> c = {"shape": (50, 50), "cs": [[(0, 0), (3, 4)], [(10, 10), (10, 30), (20, 30), (20, 10), (10, 10)]]}
    >>> r = contour_select(c, "closed and area > 100")
    >>> len(r["cs"]), r["index"].tolist(), r["reasons"]
    (1, [1], ['closed = false (asked: closed); area has no value (asked: area > 100)'])

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_contours_and_lines](../../../../examples/select_contours_and_lines.py) — `py -3.11 examples/select_contours_and_lines.py`

## 型が繋がる次の op(`contour` を入力に取れる)

[fit_circle_xld](../descriptor/fit_circle_xld.md) · [contour_features](contour_features.md)

## 同カテゴリ(`select`)

[contour_features](contour_features.md) · [line_features](line_features.md) · [line_select](line_select.md) · [line_parallel_pairs](line_parallel_pairs.md) · [select_rows](select_rows.md)

---
*Provenance: contourfeat.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
