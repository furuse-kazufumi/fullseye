---
op: object_learn
dim: spc
category: learn
in: table
out: table
gpu: なし
examples: [learn_good_bad]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# object_learn — SPC `learn` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.object_learn(table: 'dict', good: 'list[int]', bad: 'list[int]', items: 'str | list[str] | None' = None, method: 'str' = 'normal', miss_cost: 'float' = 1.0, taken: 'str | list | None' = None, part: 'str | list | None' = None, tone: 'str | list[str] | None' = None, turned: 'bool | None' = None, periods: 'dict | None' = None, folds: 'int' = 5, repeats: 'int' = 2, most_missing: 'float' = 0.05, most_items: 'int | None' = None) -> 'dict'` (実装を直接呼ぶなら `import partlearn; partlearn.object_learn(table: 'dict', good: 'list[int]', bad: 'list[int]', items: 'str | list[str] | None' = None, method: 'str' = 'normal', miss_cost: 'float' = 1.0, taken: 'str | list | None' = None, part: 'str | list | None' = None, tone: 'str | list[str] | None' = None, turned: 'bool | None' = None, periods: 'dict | None' = None, folds: 'int' = 5, repeats: 'int' = 2, most_missing: 'float' = 0.05, most_items: 'int | None' = None) -> 'dict'`、台帳から引くなら `opsspc.get("object_learn")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Learn from good and bad samples to judge parts by their features, with the errors to expect on new parts.

All settings and the limit are chosen inside the samples, by the loss ``dropped good parts + miss_cost x missed bad parts`` on parts that were
held back there; the errors told are from an outer round of parts that had no say in any choice.

Parameters
----------
table : dict
    One row per part, as :func:`object_table` gives it, or any mapping of names to columns of numbers.
good, bad : list of int
    Numbers (``label``) of the samples, at least 10 of each kind.
items : str, list or dict, optional
    Items to use, or the answer of :func:`mt_items`. Default: all numbers of the table without places and angles.
method : str
    ``"normal"``: discriminant analysis with all items, for most cases. ``"few"``: logistic regression that keeps only the items it needs.
miss_cost : float
    What a missed bad part costs, when a good part dropped costs 1.
taken : str or list, optional
    When the parts were pictured: a column of the table, or one number for each row. Default: the order of the rows. See ``series``.
part : str or list, optional
    Which rows show the same part (a column, or one number for each row), when parts were pictured more than once. They are held back together;
    otherwise the errors told are far too good. Numbers or names. Neither this column nor *taken* is used as an item.
tone : str or list, optional
    Items that depend on the light, for the second trial without them. Default: the grey and colour items of :func:`object_table`.
turned, periods
    As in :func:`mt_space`.
folds, repeats : int
    The samples are divided into *folds* parts, each held back once, and that *repeats* times over.
most_missing : float
    An item that a larger share of the samples lacks is left out.
most_items : int, optional
    With more items than this ``ValueError`` before the work begins. Default 400, for ``"few"`` 200.

Returns
-------
dict
    ``model`` (for :func:`object_judge`), ``items`` (in use), ``order`` (all items tried, the most useful first: ``item``, ``fall`` = by how much the AUC falls
    on held-back parts when its values are mixed up, ``steady`` = share of the trials that used it), ``setting`` (what was chosen inside),
    ``held_back``: ``dropped`` and ``missed`` in percent, ``dropped_at_most`` and ``missed_at_most`` (what so few samples allow at most, at 95 %: no miss
    among 30 bad parts still allows 10 %; with *part* these are parts, not pictures: each part counts once, with the share of its pictures judged
    wrong, in all rates and limits here; ``good_parts`` and ``bad_parts`` say how many there were), ``unknown_good`` and ``unknown_bad`` in percent, ``error`` (mean of the good parts
    that do not pass, unknown ones included, and the bad ones that do) with its ``width`` (95 % of the cases lie within ± that; two ways differ only when
    their difference is wider; near 0 without errors, then read ``missed_at_most``), ``auc`` with ``auc_width``, ``settings`` (of each trial), ``dropped_good`` and ``missed_bad`` (numbers of the parts judged wrong in at least half of the repeats); ``without_tone`` (the same without
    the items in *tone*, or None), ``series`` (``auc`` with which the first half of the good parts can be told from the second, ``p_value``,
    ``differ``), ``convergence`` (``iterations``, ``residual``, ``converged``), ``suspects`` (``good``,
    ``bad``: samples far from the others of their kind, as in :func:`mt_space`; none is removed), ``left_out`` and ``notes``. An empty input raises ``ValueError``.

Notes
-----
Bad samples are often pictured on another day than good ones. A model can then learn the light instead of the fault, and the trials cannot see it,
because the parts held back come from the same pictures. ``series`` is the warning: good parts should not differ by when they were taken. Take good and
bad parts in turn, and trust ``without_tone`` more when it warns.

Examples
--------
>>> import numpy as np
>>> r = np.random.default_rng(0); x = r.normal(size=(90, 3)); x[60:, 0] += 3; x[60:, 1] -= 1
>>> m = object_learn(dict(zip(["length", "weight", "other"], x.T)), good=range(1, 61), bad=range(61, 91))
>>> m["order"]["item"][0], m["held_back"]["error"] < 12
('length', True)
>>> object_judge(m, {"length": [0.0, 3.1, 90.0], "weight": [0.1, -1.0, 0.0], "other": [0.0, 0.0, 0.0]})["verdict"].tolist()
['good', 'bad', 'unknown']

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [learn_good_bad](../../../../examples/learn_good_bad.py) — `py -3.11 examples/learn_good_bad.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_judge](object_judge.md) · [drift_baseline](../drift/drift_baseline.md)

## 同カテゴリ(`learn`)

[object_judge](object_judge.md)

---
*Provenance: partlearn.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
