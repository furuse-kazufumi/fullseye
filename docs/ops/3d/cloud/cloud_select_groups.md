---
op: cloud_select_groups
dim: 3d
category: cloud
in: cloud
out: cloud
gpu: なし
examples: [select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cloud_select_groups — 3D `cloud` op

- **データ種**: `cloud` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_select_groups(cloud: 'Any', condition: 'Any' = None, *, group: 'str' = 'label', none: 'Optional[int]' = None, at: 'Any' = None, missing: 'str' = 'drop') -> 'dict'` (実装を直接呼ぶなら `import cloudsel; cloudsel.cloud_select_groups(cloud: 'Any', condition: 'Any' = None, *, group: 'str' = 'label', none: 'Optional[int]' = None, at: 'Any' = None, missing: 'str' = 'drop') -> 'dict'`、台帳から引くなら `ops3d.get("cloud_select_groups")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Select whole groups (clusters) of a point cloud by a condition, or the groups at given places.

Parameters
----------
cloud : dict
    A cloud with an attribute that holds the group of each point, as for :func:`cloud_groups`.
condition : str, optional
    A condition on the names of :data:`GROUP_ITEMS` and on ``mean_<attribute>``: ``"points > 100 and planarity >
    0.9"``, ``"top(points, 3)"`` (the three largest), ``"like(7, 20%, length, breadth)"`` (as long and broad as group
    7). Numbers in ``like`` and ``nearest`` are numbers of groups.
group : str
    The attribute with the groups.
none : int, optional
    Which number means "in no group", ``0`` or ``-1``, as in :func:`cloud_groups`.
at : (x, y, z) or array (M, 3), optional
    The groups of the points nearest to these places (a click). Together with ``condition`` both must hold.
missing : str
    For a group without a value that the condition needs, as in :func:`cloud_select`.

Returns
-------
dict
    The cloud of all points in the selected groups; their numbers do not change. ``groups`` holds the selected
    ones, ``dropped_groups`` the others with a text for each in ``reasons``; ``index``, ``keep``, ``dropped``,
    ``undecided`` and ``dropped_share`` are about the points, as in :func:`cloud_select`. Points in no group are
    dropped and counted in ``notes``.
    A cloud with no points gives an empty selection (reason: a selection may be empty).

Examples
--------
    >>> c = {"points": [(0, 0, 0), (4, 0, 0), (9, 9, 9), (5, 5, 5)], "attributes": {"label": [7, 7, 3, -1]}}
    >>> r = cloud_select_groups(c, "points > 1")
    >>> r["groups"].tolist(), r["index"].tolist(), r["reasons"]
    ([7], [0, 1], ['points = 1 (asked: points > 1)'])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md)

---
*Provenance: cloudsel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
