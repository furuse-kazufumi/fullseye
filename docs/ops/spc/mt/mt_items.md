---
op: mt_items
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

# mt_items — SPC `mt` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mt_items(table: 'dict', good: 'list[int]', bad: 'list[int]', items: 'str | list[str] | None' = None, turned: 'bool | None' = None, shrink: 'float | None' = None, periods: 'dict | None' = None, repeats: 'int' = 20, most_missing: 'float' = 0.05, most_items: 'int | None' = None) -> 'dict'` (実装を直接呼ぶなら `import mtmethod; mtmethod.mt_items(table: 'dict', good: 'list[int]', bad: 'list[int]', items: 'str | list[str] | None' = None, turned: 'bool | None' = None, shrink: 'float | None' = None, periods: 'dict | None' = None, repeats: 'int' = 20, most_missing: 'float' = 0.05, most_items: 'int | None' = None) -> 'dict'`、台帳から引くなら `opsspc.get("mt_items")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Which features tell bad parts from good ones: gain in SN ratio of using each, from an orthogonal array.

Every item is a factor with the levels *used* and *not used*. For each run of the array the distances of the bad parts are computed with the
items of that run and put into the larger-the-better SN ratio; the gain of an item is the mean with it minus the mean without it. A
positive gain says that the bad parts stand out more when the item is used.

Parameters
----------
table, good, items, turned, shrink, periods, most_missing
    As in :func:`mt_space`.
bad : list of int
    Numbers of the bad parts. The gains are about these; a kind of fault that is not among them has no say, nor has a part that is far from all
    good ones in an item without a spread: it is unknown whatever is chosen (``notes`` says how many).
repeats : int
    So often the gains are computed again from samples drawn anew (with repetition), to see which signs hold; 5 or more.
most_items : int, optional
    With more items than this ``ValueError`` before the work begins, with the time it would take. Default 600.

Returns
-------
dict
    ``item``, ``gain`` (dB, largest first), ``sn_used``, ``sn_unused`` and ``steady`` (share of the repeats with the same sign of the gain); ``use``
    (a gain above 0 in at least 9 of 10 repeats; or all items, when these together have an SN ratio more than 1 dB higher) and ``drop`` (the others),
    ``unsure`` (those in ``drop`` that do have a gain above 0, but not
    steadily; the textbooks would use them); ``array`` (L4, L8, L16 as published, then L32, L64, ... by the
    same rule; the items stand on the columns that no pair of items disturbs), ``runs`` (yes/no table) with ``run_sn``; ``sn_all``, ``sn_use`` (all
    items, and those in ``use``); ``samples`` (numbers of the ``good`` and ``bad`` parts it is based on), ``left_out``, ``missing`` and ``notes``.
    An empty input raises ``ValueError``.

Notes
-----
An item that is alike in good and bad parts can still have a gain, when it goes along with a useful one: it tells what the useful one should
have been. With many items (more than about 30) chance lets useless ones through as well.

To check a choice, give the whole answer to :func:`mt_optimize` as *items*, with other samples: ``f = mt_items(t, good[::2], bad[::2])``, then
``mt_optimize(t, good[1::2], bad[1::2], items=f)``. With the same samples it says so in ``notes``: the numbers are too good then.

Examples
--------
>>> import numpy as np
>>> r = np.random.default_rng(1); x = r.normal(size=(60, 4)); x[50:, 0] += 5
>>> f = mt_items({k: x[:, j] for j, k in enumerate("abcd")}, good=range(1, 51), bad=range(51, 61))
>>> f["use"], f["array"]
(['a'], 'L8')

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md) · [msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md) · [msa_bias_linearity](../msa/msa_bias_linearity.md)

## 同カテゴリ(`mt`)

[spc_mt_unit_space](spc_mt_unit_space.md) · [spc_mt_distance](spc_mt_distance.md) · [spc_mt_sn_ratio](spc_mt_sn_ratio.md) · [mt_space](mt_space.md) · [mt_distance](mt_distance.md) · [mt_limit](mt_limit.md) · [mt_ranges](mt_ranges.md) · [mt_optimize](mt_optimize.md)

---
*Provenance: mtmethod.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
