---
op: object_suggest
dim: blob
category: select
in: labels2d
out: table
gpu: なし
examples: [object_table_select]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# object_suggest — BLOB `select` op

- **データ種**: `labels2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.object_suggest(regions: 'Any', good: 'Any', bad: 'Any', image: 'Any' = None, features: 'str | list[str] | None' = None, spacing: 'Any' = None, terms: 'int' = 3, turned: 'bool | None' = None) -> 'dict'` (実装を直接呼ぶなら `import objtable; objtable.object_suggest(regions: 'Any', good: 'Any', bad: 'Any', image: 'Any' = None, features: 'str | list[str] | None' = None, spacing: 'Any' = None, terms: 'int' = 3, turned: 'bool | None' = None) -> 'dict'`、台帳から引くなら `opsblob.get("object_suggest")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Propose a condition for :func:`object_select` that keeps the good samples and drops the bad ones.

The proposal is a starting point to look at, not a finding: with few samples many items separate them by chance, and
``chance`` says how many.

Parameters
----------
regions, image, spacing
    As in :func:`object_table`.
good, bad : list of int
    Numbers of regions that must stay and of regions that must go, at least one each.
features : str or list, optional
    Items to consider; default ``basic``, ``shape`` and what the picture allows, without places and angles.
terms : int
    At most so many items are joined with *and*.
turned : bool, optional
    Do the parts lie in any direction? ``True``: items that change when a part is turned (``width``, ``extent``, places and angles, see
    ``turning`` in :func:`object_items`) are left out. ``False``: they always lie the same way, nothing is said about turning.
    Default: all items are considered, and ``notes`` warns when the good samples lie in different directions.

Returns
-------
dict
    ``where`` (the condition; empty text when nothing helps), ``separable`` (does it divide all samples correctly), ``wrong`` (numbers of
    bad samples that it still keeps), ``options`` (single items that divide the samples alone, widest gap first, each with ``where``,
    ``margin`` = gap between the groups in units of their own spread, ``good`` and ``bad`` ranges), ``chance`` (how often a
    condition as good as this is found when good and bad are mixed up at random), ``sure`` (False when that is 0.05 or more),
    ``turn_risk`` (item of the condition to what turning a part does to it: another value, or a swing by the pixels alone that is wider
    than the distance between the limit and the nearest sample; empty with ``turned=False``) and ``notes``.

Examples
--------
>>> import numpy as np
>>> lab = np.zeros((30, 80), np.int32)
>>> for k, w in enumerate((10, 11, 12, 20, 21), 1): lab[5:15, 15 * k - 14:15 * k - 14 + min(w, 14)] = k
>>> object_suggest(lab, good=[1, 2, 3], bad=[4, 5], features="width")["where"]
'width < 13'

## 詳しい使い方ガイド

- [blob_analysis ファミリ ガイド](../guides/blob_analysis.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [object_table_select](../../../../examples/object_table_select.py) — `py -3.11 examples/object_table_select.py`

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`select`)

[blob_select](blob_select.md) · [blob_select_largest](blob_select_largest.md) · [blob_select_at](blob_select_at.md) · [region_select_at](region_select_at.md) · [blob_select_in](blob_select_in.md) · [region_select_in](region_select_in.md) · [object_select](object_select.md)

---
*Provenance: objtable.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
