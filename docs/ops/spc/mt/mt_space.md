---
op: mt_space
dim: spc
category: mt
in: table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# mt_space — SPC `mt` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mt_space(table: 'dict', good: 'list[int] | None' = None, items: 'str | list[str] | None' = None, turned: 'bool | None' = None, shrink: 'float | None' = None, periods: 'dict | None' = None, most_missing: 'float' = 0.05) -> 'dict'` (実装を直接呼ぶなら `import mtmethod; mtmethod.mt_space(table: 'dict', good: 'list[int] | None' = None, items: 'str | list[str] | None' = None, turned: 'bool | None' = None, shrink: 'float | None' = None, periods: 'dict | None' = None, most_missing: 'float' = 0.05) -> 'dict'`、台帳から引くなら `opsspc.get("mt_space")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The unit space of the MT method: what good parts look like, as mean, spread and correlation of their features.

Parameters
----------
table : dict
    One row per part, as :func:`object_table` gives it, or any mapping of names to columns of numbers.
good : list of int, optional
    Numbers (``label``) of the good parts. Default: all rows are good.
items : str, list or dict, optional
    Items to use, or the answer of :func:`mt_items` (its ``use``). Default: all numbers of the table without places and angles.
turned : bool, optional
    ``True``: the parts lie in any direction, leave out items that change with it. As in :func:`object_suggest`.
shrink : float, optional
    How far the correlation is drawn towards none, 0 to 1. Default 0 with at least three good parts per item, otherwise the share by Ledoit and
    Wolf, and a note.
periods : dict, optional
    Period of columns that are angles, for example ``{"turn": 360}``. Those of :func:`object_table` are known.
most_missing : float
    An item that a larger share of the good parts lacks is left out (never for a single part). One missing value leaves a part without a distance.
    With 1 no item goes for that reason. On a real table (SECOM, 590 items) 0.05 left 11 % of the good parts without a distance, 0.2 left 38 %.

Returns
-------
dict
    ``items`` (those in use), ``mean``, ``std``, ``corr``, ``inv_corr``, ``n``, ``p``, ``shrink``, ``periods``, ``centres`` (mean direction of each angle: it is measured from there);
    ``md_sq`` of the good parts (mean ``(n - 1) / n``), ``md_sq_new`` (of each good part measured by the others: what new good parts will have,
    larger than 1; ``nan`` when the others are all alike there, so that nothing measures it);
    ``suspects`` (good samples far from most others, perhaps bad ones: ``label``, ``md_sq``, ``item``; ``checked`` False: could not be told; nothing is removed), ``watch`` (items that are not
    in the distance, and from where on a value is unlike all good parts), ``units``,
    ``left_out`` (item to reason), ``missing`` (item to the share of the good parts that lack it, also for items in use), ``constant`` (items with a
    single value among the good parts) and ``notes``. An empty input or fewer than
    5 good parts raise ``ValueError``.

Notes
-----
What happens to difficult items, always with a reason in ``left_out``: a value that is the same in all good parts has no spread; an item that
repeats another (correlation above 0.9995) or follows from the others would make the correlation unsolvable, the first one stays;
an item that many good parts lack goes (*most_missing*), otherwise the parts without a value go. An angle is measured from the mean
direction, so that -179 and 179 are 2 apart; when the good parts lie in every direction it goes.

The method of the adjoint matrix (MTA) is not offered: for every solvable matrix it is the same distance times the determinant, and
for a matrix that lacks two or more ranks the adjoint is zero.

Examples
--------
>>> import numpy as np
>>> r = np.random.default_rng(0); a = r.normal(size=60)
>>> s = mt_space({"length": 50 + a, "weight": 9 + 0.2 * a + 0.05 * r.normal(size=60), "holes": np.zeros(60)})
>>> s["items"], round(s["md_sq_mean"] * 60, 6), list(s["left_out"])
(['length', 'weight'], 59.0, ['holes'])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md) · [msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md) · [msa_bias_linearity](../msa/msa_bias_linearity.md)

## 同カテゴリ(`mt`)

[spc_mt_unit_space](spc_mt_unit_space.md) · [spc_mt_distance](spc_mt_distance.md) · [spc_mt_sn_ratio](spc_mt_sn_ratio.md) · [mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md)

---
*Provenance: mtmethod.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
