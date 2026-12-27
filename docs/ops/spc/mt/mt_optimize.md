---
op: mt_optimize
dim: spc
category: mt
in: table
out: table
gpu: なし
examples: [mt_good_bad]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# mt_optimize — SPC `mt` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mt_optimize(table: 'dict', good: 'list[int]', bad: 'list[int] | None' = None, items: 'str | list[str] | None' = None, miss_cost: 'float' = 1.0, allowed: 'float | None' = None, terms: 'int' = 3, turned: 'bool | None' = None, shrink: 'float | None' = None, periods: 'dict | None' = None, folds: 'int' = 5, most_missing: 'float' = 0.05, most_items: 'int | None' = None) -> 'dict'` (実装を直接呼ぶなら `import mtmethod; mtmethod.mt_optimize(table: 'dict', good: 'list[int]', bad: 'list[int] | None' = None, items: 'str | list[str] | None' = None, miss_cost: 'float' = 1.0, allowed: 'float | None' = None, terms: 'int' = 3, turned: 'bool | None' = None, shrink: 'float | None' = None, periods: 'dict | None' = None, folds: 'int' = 5, most_missing: 'float' = 0.05, most_items: 'int | None' = None) -> 'dict'`、台帳から引くなら `opsspc.get("mt_optimize")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

From good and bad samples to a condition: useful features, the limit of the distance, ranges, and what each of them gets wrong.

Builds the unit space of the good parts, keeps the items with a gain (:func:`mt_items`), sets the limit of the distance (:func:`mt_limit`) and
the ranges of single items (:func:`mt_ranges`), and compares the two ways. A limit of the distance is a tilted ellipse, ranges are a
box: they are never the same, and ``compare`` says what the box loses.

Parameters
----------
table, good, items, turned, shrink, periods, most_missing
    As in :func:`mt_space`. When *items* is the answer of :func:`mt_items`, give other samples here than there; ``notes`` says when some are the same.
bad : list of int, optional
    Numbers of the bad parts. Without them there is no choice of items, the limit comes from *allowed*, and nothing is said about what passes.
miss_cost, terms
    As in :func:`mt_ranges`.
allowed : float, optional
    Share of the good parts that may be dropped by the limit of the distance, instead of the least loss. Without *bad*: 0.01.
folds : int
    So many times a part of the samples is held back and everything is made again without it.
most_items : int, optional
    With more items than this ``ValueError`` before the work begins, with the time it would take and another way. Default 200.

Returns
-------
dict
    ``items`` (as from :func:`mt_items`; None without bad parts), ``space``, ``limit`` (as from :func:`mt_limit`), ``where_md`` (the condition on the column
    ``md_sq`` of ``table``), ``ranges`` (as from :func:`mt_ranges`), ``where`` (its condition for :func:`object_select`), ``where_known`` (outside it a
    part is unlike all good samples in some item, also in those that ``where`` does not look at: use both, ``where_known and where``),
    ``suspects`` (good samples far from the others, perhaps bad ones: ``label``, ``md_sq``, ``item``, ``checked``; an empty list is no proof that all are good),
    ``unknown`` (numbers of the ``good`` and ``bad`` samples without a verdict by the distance), ``table`` (with ``md_sq``),
    ``compare``: for ``samples`` and for ``held_back`` the numbers of the ``dropped_good`` and ``missed_bad`` parts by ``md`` and by ``box``,
    ``unknown_good`` and ``unknown_bad`` (a value is missing: they do not pass, and are counted neither as right nor as dropped), and what the box
    gets wrong beyond the distance (``extra_dropped``, ``extra_missed``); ``held_back`` is None when there are too few samples,
    or when they give no unit space without the ones held back (``notes`` says which).
    ``advice``: ``"box"`` (as good as the distance and easier to read), ``"md"`` (the box loses more), ``"none"`` (neither is better than
    keeping or dropping everything) or ``"good only"``; ``chance`` (how likely the held-back distances come out so without any
    difference; ``nan`` when nothing was held back) and ``notes``. An empty input raises ``ValueError``.

Examples
--------
>>> import numpy as np
>>> r = np.random.default_rng(3); a = r.normal(size=(90, 3)); a[:, 1] = 0.95 * a[:, 0] + 0.3 * a[:, 1]
>>> a[60:, 1] -= 2.2 * np.sign(a[60:, 0])                                   # bad: length and weight do not belong together
>>> o = mt_optimize({"length": a[:, 0], "weight": a[:, 1]}, good=range(1, 61), bad=range(61, 91))
>>> o["items"]["use"], o["advice"]
(['weight', 'length'], 'md')

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [mt_good_bad](../../../../examples/mt_good_bad.py) — `py -3.11 examples/mt_good_bad.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md) · [msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md) · [msa_bias_linearity](../msa/msa_bias_linearity.md)

## 同カテゴリ(`mt`)

[spc_mt_unit_space](spc_mt_unit_space.md) · [spc_mt_distance](spc_mt_distance.md) · [spc_mt_sn_ratio](spc_mt_sn_ratio.md) · [mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md)

---
*Provenance: mtmethod.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
