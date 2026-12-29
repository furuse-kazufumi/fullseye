---
op: group_count
dim: shape2d
category: group
in: table
out: table
gpu: なし
examples: [group_parts]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# group_count — SHAPE2D `group` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_count(table: 'Any', *, largest: 'int' = 10, names: 'Union[str, Iterable[str], None]' = None, scale: 'Union[str, Mapping[str, float]]' = 'auto', weights: 'Optional[Mapping[str, float]]' = None, periods: 'Optional[Mapping[str, float]]' = None, seed: 'int' = 0) -> 'dict'` (実装を直接呼ぶなら `import grouping; grouping.group_count(table: 'Any', *, largest: 'int' = 10, names: 'Union[str, Iterable[str], None]' = None, scale: 'Union[str, Mapping[str, float]]' = 'auto', weights: 'Optional[Mapping[str, float]]' = None, periods: 'Optional[Mapping[str, float]]' = None, seed: 'int' = 0) -> 'dict'`、台帳から引くなら `opsshape2d.get("group_count")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

How many groups do the rows of a table form? A number, or 0 when that is not clear.

k-means is tried with 2, 3, ... groups. For each the silhouette is computed: 1 when every row is much nearer to its own
group than to the next, 0 when it is between two. The same is done with rows without any groups (spread evenly, and one
normal distribution of the same shape), because k-means finds something there too. The number is clear when the best
silhouette is at least 0.5, 0.1 above those, 0.02 above the other numbers, and not at ``largest``. The answer is about round groups: for
crescents and rings ``group_density`` finds the number itself.

Parameters
----------
table, names, scale, weights, periods, seed
    As in ``group_kmeans``. An empty input (no rows) is refused with ValueError. At most 3000 rows are looked at.
largest : int
    The largest number of groups to try.

Returns
-------
dict
    ``k``: the number, or 0 when it is not clear. ``clear``, ``reason`` (a sentence), ``best`` (the highest silhouette,
    clear or not) and ``elbow`` (where the curve of ``within`` bends most). ``tried``: a table with ``k``,
    ``silhouette``, ``without_groups`` (the highest silhouette of rows without groups) and ``within``.

Examples
--------
    >>> import numpy as np
    >>> x = np.random.default_rng(0).normal(size=(300, 2))
    >>> x[100:200] += 12; x[200:] += (12, -12)
    >>> group_count(x)["k"], group_count(x[:100])["k"]
    (3, 0)

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [group_parts](../../../../examples/group_parts.py) — `py -3.11 examples/group_parts.py`

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](../select/select_rows.md) · [group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_assign](group_assign.md)

## 同カテゴリ(`group`)

[group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_assign](group_assign.md) · [group_pixels](group_pixels.md) · [group_labelimage](group_labelimage.md) · [group_label_convert](group_label_convert.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
