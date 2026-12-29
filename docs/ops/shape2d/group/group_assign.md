---
op: group_assign
dim: shape2d
category: group
in: table × table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# group_assign — SHAPE2D `group` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_assign(groups: 'Mapping', table: 'Any', *, limit: 'Optional[float]' = None) -> 'dict'` (実装を直接呼ぶなら `import grouping; grouping.group_assign(groups: 'Mapping', table: 'Any', *, limit: 'Optional[float]' = None) -> 'dict'`、台帳から引くなら `opsshape2d.get("group_assign")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Put new rows into groups that were made before, with the same centres and scales.

The next part is judged by the standard of the first: groups are not made anew and keep their numbers.

Parameters
----------
groups : dict
    The answer of ``group_kmeans``, ``group_density`` or ``group_mixture`` (or its ``model``).
table : dict, cloud or array
    New rows with the same columns. An empty input (no rows) returns empty columns (reason: a picture without parts is
    an ordinary case).
limit : float, optional
    For k-means and mixtures: a row farther out than ``limit`` times the farthest row the group was made of gets
    0. 1 allows what was there before; left out, every row gets a group. (Crowds have their radius.)

Returns
-------
dict
    ``label``: the group of each new row, 0 for none. ``distance``: to the centre as a share of the farthest row of
    that group (above 1: outside of what was there before); for crowds, to the nearest crowded row as a share of the
    radius, ``nan`` when there is none within it. ``outside``, ``reasons``, ``missing``, ``count``, ``notes``.

Examples
--------
    >>> r = group_kmeans([[0.0], [1.0], [10.0], [11.0], [12.0]], 2)
    >>> group_assign(r, [[0.4], [30.0]])["label"].tolist(), group_assign(r, [[0.4], [30.0]], limit=2)["label"].tolist()
    ([2, 1], [2, 0])

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](../select/select_rows.md) · [group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md)

## 同カテゴリ(`group`)

[group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_pixels](group_pixels.md) · [group_labelimage](group_labelimage.md) · [group_label_convert](group_label_convert.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
