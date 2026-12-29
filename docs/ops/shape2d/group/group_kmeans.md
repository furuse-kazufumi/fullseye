---
op: group_kmeans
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

# group_kmeans — SHAPE2D `group` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_kmeans(table: 'Any', k: 'int', *, names: 'Union[str, Iterable[str], None]' = None, scale: 'Union[str, Mapping[str, float]]' = 'auto', weights: 'Optional[Mapping[str, float]]' = None, periods: 'Optional[Mapping[str, float]]' = None, starts: 'int' = 5, seed: 'int' = 0) -> 'dict'` (実装を直接呼ぶなら `import grouping; grouping.group_kmeans(table: 'Any', k: 'int', *, names: 'Union[str, Iterable[str], None]' = None, scale: 'Union[str, Mapping[str, float]]' = 'auto', weights: 'Optional[Mapping[str, float]]' = None, periods: 'Optional[Mapping[str, float]]' = None, starts: 'int' = 5, seed: 'int' = 0) -> 'dict'`、台帳から引くなら `opsshape2d.get("group_kmeans")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Put the rows of a table (points, regions, colours) into k groups around k centres (k-means).

Good for round groups of similar width, and to divide something evenly. It cuts crescents and rings apart, splits a
wide group next to narrow ones, and gives stray rows a group too: use ``group_density`` or ``group_mixture`` there.
It always finds ``k`` groups, also where there are none: ask ``group_count``.

Parameters
----------
table : dict, cloud or array
    Name → one value per row; or a point cloud (dict with ``points``); or an array (rows, columns). An empty input
    (no rows) is refused with ValueError.
k : int
    Number of groups.
names : list of str, optional
    The columns to group by. Default: all columns of numbers except ``label`` and ``index``; x, y, z of a cloud.
scale : str or dict
    What each column is divided by before distances are compared. ``"auto"``: nothing for an array or for columns of one
    kind (x, y, z), else as ``"width"``: the width of the middle 90 % of its values, one common width for x, y, z or
    red, green, blue, half the period for an angle. ``"none"``: nothing. A dict name → number: these. The numbers used
    are in ``scales`` of the answer.
weights : dict, optional
    Name → how much a column counts (1 is normal, 2 counts double).
periods : dict, optional
    Name → after how much an angle comes round (180 for an axis, 360 for a direction, 0 for a plain number). Needed for
    angles that are not values of ``contour_features`` / ``line_features``.
starts : int
    How often to begin anew; the best answer is taken.
seed : int
    For the random starts. The same seed gives the same answer.

Returns
-------
dict
    ``label``: the group of each row, from 1 with the largest first, 0 for a row in no group. ``count``. ``sureness``
    per row: 0 half way between two centres, 1 at its own. ``groups``: a table with ``label``, ``size``, ``share``,
    ``mean_<name>`` and ``spread_<name>`` (standard deviation). ``outside`` and ``reasons``: rows without a group and
    why; ``missing``: those without a value. ``scales``, ``weights``, ``periods``, ``names``, ``notes``. ``within``:
    sum of the squared distances to the centres. ``model``: for ``group_assign``.

Examples
--------
    >>> r = group_kmeans({"length": [10, 11, 30, 31, 32, None], "width": [2, 2, 5, 5, 5, 5]}, 2)
    >>> r["label"].tolist(), r["groups"]["mean_length"].tolist(), r["reasons"]
    ([2, 2, 1, 1, 1, 0], [31.0, 10.5], ['no value in length'])

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [group_parts](../../../../examples/group_parts.py) — `py -3.11 examples/group_parts.py`

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](../select/select_rows.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_assign](group_assign.md)

## 同カテゴリ(`group`)

[group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_assign](group_assign.md) · [group_pixels](group_pixels.md) · [group_labelimage](group_labelimage.md) · [group_label_convert](group_label_convert.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
