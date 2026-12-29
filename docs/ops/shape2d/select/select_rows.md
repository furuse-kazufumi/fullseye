---
op: select_rows
dim: shape2d
category: select
in: table
out: table
gpu: なし
examples: [mt_good_bad, select_contours_and_lines]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# select_rows — SHAPE2D `select` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.select_rows(table: 'Mapping[str, Sequence]', condition: 'Any', *, missing: 'str' = 'drop', periods: 'Optional[Mapping[str, float]]' = None) -> 'Selection'` (実装を直接呼ぶなら `import selectcond; selectcond.select_rows(table: 'Mapping[str, Sequence]', condition: 'Any', *, missing: 'str' = 'drop', periods: 'Optional[Mapping[str, float]]' = None) -> 'Selection'`、台帳から引くなら `opsshape2d.get("select_rows")`)
- **台帳経由の戻り値**: `fullseye.ledger.select_rows(...)` は**宣言 out 型 `table` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が要るときは `fullseye.ledger.select_rows.raw(...)`、または `selectcond.select_rows` を直接呼ぶ。
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Which rows of a table satisfy a condition, and why the others do not.

Parameters
----------
table : mapping
    Feature name → one value per row (a list or a 1-D array of numbers, yes/no or text). Only the columns that
    the condition names are read; all of those must have the same length.
condition : str, Condition or mapping
    For example ``"area > 200 and circularity > 0.8"``; the whole language is described at the top of this
    module. A mapping name → ``(low, high)`` asks for every one of the ranges. An unknown name is refused
    with the closest names.
missing : str
    A row whose answer hangs on a missing value (``nan``, ``None``, masked): ``"drop"`` (default) drops it,
    ``"keep"`` keeps it, ``"error"`` refuses the call. In every case ``missing`` of the result lists it.
periods : mapping, optional
    Name → period of a circular value, e.g. ``{"angle": 180}``. Ranges, ``near``, ``like`` and ``nearest`` then
    go round: ``angle in [170, 10]`` is the 20 degrees around 0. ``<`` and ``>`` stay plain comparisons.

Returns
-------
Selection
    ``kept``, ``dropped`` and ``missing`` (row numbers of the input), ``keep`` (yes/no per row), ``checks`` (the
    answers per comparison), ``dropped_share``, ``notes`` (what could not be judged) and ``reasons()`` (texts,
    made when asked for). Through ``fullseye.ledger.select_rows``: the plain dict of :meth:`Selection.to_dict`
    (there the undecided rows are under ``undecided``).

Examples
--------
    >>> t = {"area": [120, 300, 250, 900], "circularity": [0.9, 0.85, 0.4, None]}
    >>> r = select_rows(t, "area > 200 and circularity > 0.8")
    >>> r.kept.tolist(), r.dropped.tolist(), r.missing.tolist()
    ([1], [0, 2, 3], [3])
    >>> r.reasons()[1]
    'circularity = 0.4 (asked: circularity > 0.8)'

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [mt_good_bad](../../../../examples/mt_good_bad.py) — `py -3.11 examples/mt_good_bad.py`
- [select_contours_and_lines](../../../../examples/select_contours_and_lines.py) — `py -3.11 examples/select_contours_and_lines.py`

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [group_kmeans](../group/group_kmeans.md) · [group_density](../group/group_density.md) · [group_mixture](../group/group_mixture.md) · [group_count](../group/group_count.md) · [group_assign](../group/group_assign.md)

## 同カテゴリ(`select`)

[contour_features](contour_features.md) · [contour_select](contour_select.md) · [line_features](line_features.md) · [line_select](line_select.md) · [line_parallel_pairs](line_parallel_pairs.md)

---
*Provenance: selectcond.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
