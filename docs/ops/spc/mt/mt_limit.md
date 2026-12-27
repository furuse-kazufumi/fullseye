---
op: mt_limit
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

# mt_limit — SPC `mt` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mt_limit(good: 'Any', bad: 'Any' = None, miss_cost: 'float' = 1.0, allowed: 'float | None' = None) -> 'dict'` (実装を直接呼ぶなら `import mtmethod; mtmethod.mt_limit(good: 'Any', bad: 'Any' = None, miss_cost: 'float' = 1.0, allowed: 'float | None' = None) -> 'dict'`、台帳から引くなら `opsspc.get("mt_limit")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The limit of ``md_sq`` above which a part is dropped, from the cost of a missed bad part or the share of good parts to lose.

Parameters
----------
good : dict or array_like
    Answer of :func:`mt_space`, or ``md_sq`` of good parts that were *not* used for the unit space (those that were look closer than new ones).
bad : array_like, optional
    ``md_sq`` of bad parts. Then, without *allowed*, the limit is where ``dropped good parts + miss_cost x missed bad parts`` is least.
miss_cost : float
    What a missed bad part costs, when a good part dropped costs 1.
allowed : float, optional
    Share of the good parts that may be dropped, for example 0.01. Default without *bad*: 0.01.

Returns
-------
dict
    ``limit``; ``by``: ``"loss"``, ``"counted"`` (from the good parts themselves, when 5 or more lie beyond the limit, or 1 or more and F does not fit), ``"F"`` (from the
    distribution that ``md_sq`` of new parts has when the items are normally distributed) or ``"largest good part"`` (a good part lies beyond
    that, or there is no such distribution); ``counted`` and ``F`` (both limits, ``nan`` when there is none); ``fit`` (does that distribution hold:
    ``p_value`` of a Kolmogorov-Smirnov test, and the ``share_beyond`` its 95 % line, which
    should be 0.05); ``dropped_good``, ``missed_bad`` (shares among the samples given, ``nan`` without bad ones), ``curve`` (``limit``, ``dropped``,
    ``missed``, to draw), ``suspects`` (as in :func:`mt_space`, None for bare distances), ``limit_without_suspects`` (``nan``: none, or not known) and ``notes``. An empty input raises ``ValueError``.

Examples
--------
>>> mt_limit([0.4, 0.8, 1.1, 1.9, 0.7], bad=[1.5, 6.0, 9.0], miss_cost=5)["limit"]
1.28
>>> mt_limit([0.4, 0.8, 1.1, 1.9, 0.7], bad=[1.5, 6.0, 9.0], miss_cost=0.5)["limit"]
3.4

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md) · [msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md) · [msa_bias_linearity](../msa/msa_bias_linearity.md)

## 同カテゴリ(`mt`)

[spc_mt_unit_space](spc_mt_unit_space.md) · [spc_mt_distance](spc_mt_distance.md) · [spc_mt_sn_ratio](spc_mt_sn_ratio.md) · [mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_items](mt_items.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md)

---
*Provenance: mtmethod.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
