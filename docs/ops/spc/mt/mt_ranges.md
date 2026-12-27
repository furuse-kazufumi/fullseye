---
op: mt_ranges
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

# mt_ranges — SPC `mt` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mt_ranges(table: 'dict', good: 'list[int]', bad: 'list[int] | None' = None, items: 'str | list[str] | None' = None, miss_cost: 'float' = 1.0, terms: 'int' = 3, allowed: 'float | None' = None, turned: 'bool | None' = None, periods: 'dict | None' = None) -> 'dict'` (実装を直接呼ぶなら `import mtmethod; mtmethod.mt_ranges(table: 'dict', good: 'list[int]', bad: 'list[int] | None' = None, items: 'str | list[str] | None' = None, miss_cost: 'float' = 1.0, terms: 'int' = 3, allowed: 'float | None' = None, turned: 'bool | None' = None, periods: 'dict | None' = None) -> 'dict'`、台帳から引くなら `opsspc.get("mt_ranges")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

A low and a high limit for single features with the least loss on good and bad samples, as a condition for :func:`object_select`.

The loss is ``dropped good parts + miss_cost x missed bad parts``. For each item the best interval is found exactly; items are added one after
the other, and all limits are set anew each time.

Parameters
----------
table, good, items, turned, periods
    As in :func:`mt_space`.
bad : list of int, optional
    Numbers of the bad parts. Without them the ranges only say what good parts look like: every item gets one, wide enough that a new good part
    leaves any of them with the probability *allowed*. Which items matter, and what passes, cannot be known then.
miss_cost : float
    What a missed bad part costs, when a good part dropped costs 1.
terms : int
    At most so many items get limits.
allowed : float, optional
    Only without *bad*, see there (0.01 when not given). With bad parts the loss decides, and ``notes`` says that it was not used.

Returns
-------
dict
    ``where`` (the condition; empty when no limit lowers the loss), ``ranges`` (item to ``(low, high)``, ``None`` = open), ``dropped_good`` and
    ``missed_bad`` (numbers of the samples it gets wrong; ``missed_bad`` is None without bad ones), ``loss``, ``chance`` (how often limits as good are
    found when good and bad are mixed up at random) and ``sure`` (False when that is 0.05 or more), ``turn_risk`` as in
    :func:`object_suggest`, ``histograms`` (item to ``edges``, ``good``, ``bad``, ``low``, ``high``), ``periods`` for ``select_rows`` and ``notes``. An
    empty input raises ``ValueError``.

Notes
-----
The search is good, not perfect: against trying every box of two items it missed the least loss in 1 of 200 small cases, by 1.

These are the numbers on the samples from which the limits were made: new parts do worse. :func:`mt_optimize` checks that.

Examples
--------
>>> t = {"area": [10, 11, 12, 13, 30, 31, 9.5, 12.5], "holes": [0, 0, 0, 0, 0, 0, 0, 1]}
>>> mt_ranges(t, good=[1, 2, 3, 4], bad=[5, 6, 7, 8])["where"]
'area in [9.75, 22.0] and holes < 0.5'

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_optimize](mt_optimize.md) · [msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md) · [msa_bias_linearity](../msa/msa_bias_linearity.md)

## 同カテゴリ(`mt`)

[spc_mt_unit_space](spc_mt_unit_space.md) · [spc_mt_distance](spc_mt_distance.md) · [spc_mt_sn_ratio](spc_mt_sn_ratio.md) · [mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_optimize](mt_optimize.md)

---
*Provenance: mtmethod.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
