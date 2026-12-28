---
op: mt_distance
dim: spc
category: mt
in: table × table
out: table
gpu: なし
examples: [mt_good_bad]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# mt_distance — SPC `mt` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mt_distance(space: 'dict', table: 'dict') -> 'dict'` (実装を直接呼ぶなら `import mtmethod; mtmethod.mt_distance(space: 'dict', table: 'dict') -> 'dict'`、台帳から引くなら `opsspc.get("mt_distance")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The table with the Mahalanobis distance of every part from the unit space as a further column, ``md_sq``.

Parameters
----------
space : dict
    Answer of :func:`mt_space`.
table : dict
    Table with at least the items of the unit space, in the same units.

Returns
-------
dict
    The table with two more columns: ``md_sq`` (squared distance / number of items, about 1 for good parts; ``nan`` = unknown: a value
    is missing, or an item that the distance does not use is far from all good samples, ``missing`` tells which) and
    ``md_item`` (the item with the largest share in it). Keep or drop with ``select_rows(answer, "md_sq < 2.4")``. An empty input (no
    rows) gives empty columns.

Examples
--------
>>> import numpy as np
>>> r = np.random.default_rng(0); a = r.normal(size=60)
>>> s = mt_space({"length": 50 + a, "weight": 9 + 0.2 * a + 0.05 * r.normal(size=60)})
>>> t = mt_distance(s, {"length": [50.0, 51.5], "weight": [9.0, 8.7]})      # the second: each within 1.5 sigma, together impossible
>>> [bool(v) for v in t["md_sq"] < 5]
[True, False]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [mt_good_bad](../../../../examples/mt_good_bad.py) — `py -3.11 examples/mt_good_bad.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](mt_space.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md) · [msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md) · [msa_bias_linearity](../msa/msa_bias_linearity.md)

## 同カテゴリ(`mt`)

[spc_mt_unit_space](spc_mt_unit_space.md) · [spc_mt_distance](spc_mt_distance.md) · [spc_mt_sn_ratio](spc_mt_sn_ratio.md) · [mt_space](mt_space.md) · [mt_items](mt_items.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md)

---
*Provenance: mtmethod.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
