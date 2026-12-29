---
op: group_density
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

# group_density — SHAPE2D `group` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_density(table: 'Any', radius: 'Optional[float]' = None, *, min_rows: 'int' = 10, names: 'Union[str, Iterable[str], None]' = None, scale: 'Union[str, Mapping[str, float]]' = 'auto', weights: 'Optional[Mapping[str, float]]' = None, periods: 'Optional[Mapping[str, float]]' = None, seed: 'int' = 0) -> 'dict'` (実装を直接呼ぶなら `import grouping; grouping.group_density(table: 'Any', radius: 'Optional[float]' = None, *, min_rows: 'int' = 10, names: 'Union[str, Iterable[str], None]' = None, scale: 'Union[str, Mapping[str, float]]' = 'auto', weights: 'Optional[Mapping[str, float]]' = None, periods: 'Optional[Mapping[str, float]]' = None, seed: 'int' = 0) -> 'dict'`、台帳から引くなら `opsshape2d.get("group_density")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Find the crowds among the rows of a table, of any shape, and leave stray rows out (DBSCAN).

A row with at least ``min_rows`` rows within ``radius`` (itself counted) is in a crowd; crowds that touch are one
group. The number of groups is not asked. It follows crescents and rings, and its weak side is one radius for all: a
thin group next to a dense one is lost or the dense ones melt together, and a bridge of rows joins two groups. With
many columns (more than about 10) distances become alike and nothing stands out.

Parameters
----------
table : dict, cloud or array
    As in ``group_kmeans``. An empty input (no rows) is refused with ValueError.
radius : float, optional
    How near neighbours are, in the unit of the coordinates, or of the scaled columns when ``scales`` are not 1. Left out,
    the radius is taken from the longest range over which the number of groups stays the same; ``radius`` of the answer
    holds it, and ``notes`` says when that is not clear. With more than 20000 rows that search and the crowds
    come from 20000 of them, and every other row joins the group of the nearest crowded one within the radius.
min_rows : int
    How many rows make a crowd. More of them ignore more noise.
names, scale, weights, periods
    As in ``group_kmeans``.
seed : int
    For the choice of the 20000 rows.

Returns
-------
dict
    As ``group_kmeans``, with ``core`` (the row is inside a crowd, not at its edge) in place of ``sureness``, and
    ``radius``, ``min_rows``. The rows in ``outside`` have the number of rows near them in ``reasons``.

Examples
--------
    >>> r = group_density([[0, 0], [0, 1], [1, 0], [9, 9], [9, 8], [50, 0]], radius=1.5, min_rows=2)
    >>> r["label"].tolist(), r["reasons"]
    ([1, 1, 1, 2, 2, 0], ['1 rows within 1.5 (asked: 2), and no crowded row there'])

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [group_parts](../../../../examples/group_parts.py) — `py -3.11 examples/group_parts.py`

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](../select/select_rows.md) · [group_kmeans](group_kmeans.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_assign](group_assign.md)

## 同カテゴリ(`group`)

[group_kmeans](group_kmeans.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_assign](group_assign.md) · [group_pixels](group_pixels.md) · [group_labelimage](group_labelimage.md) · [group_label_convert](group_label_convert.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
