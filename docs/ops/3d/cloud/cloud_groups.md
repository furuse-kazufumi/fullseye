---
op: cloud_groups
dim: 3d
category: cloud
in: cloud
out: table
gpu: なし
examples: [select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# cloud_groups — 3D `cloud` op

- **データ種**: `cloud` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_groups(cloud: 'Any', names: 'Union[str, Iterable[str], None]' = None, *, group: 'str' = 'label', none: 'Optional[int]' = None) -> 'dict'` (実装を直接呼ぶなら `import cloudsel; cloudsel.cloud_groups(cloud: 'Any', names: 'Union[str, Iterable[str], None]' = None, *, group: 'str' = 'label', none: 'Optional[int]' = None) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_groups")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure the groups (clusters) of a point cloud: a table with one row per group.

Parameters
----------
cloud : dict
    A cloud with an attribute that holds the group of each point, for example from ``euclidean_cluster``:
    ``cloud_make(points, attributes={"label": numbers})``. Points with ``nan`` are in no group.
names : str or list of str, optional
    The values wanted, see :data:`GROUP_ITEMS`, or ``mean_<attribute>``. Default: all of :data:`GROUP_ITEMS`.
group : str
    The attribute with the groups.
none : int, optional
    Which number means "in no group": ``0`` (groups count from 1) or ``-1`` (every negative one; groups count from 0, as
    ``euclidean_cluster`` gives them). Without it negative numbers settle the matter; a 0 without any negative number
    is refused, because it could mean either.

Returns
-------
dict
    Name → array with one entry per group, in ascending order of ``label``, which keeps the number of the cloud.
    A value that does not exist is ``nan``. A cloud with no points gives an empty table
    (reason: a selection may be empty).

Examples
--------
    >>> c = {"points": [(0, 0, 0), (4, 0, 0), (9, 9, 9), (5, 5, 5)], "attributes": {"label": [7, 7, 3, -1]}}
    >>> t = cloud_groups(c, ["label", "points", "size_x"])
    >>> t["label"].tolist(), t["points"].tolist(), t["size_x"].tolist()
    ([3, 7], [1, 2], [0.0, 4.0])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md)

---
*Provenance: cloudsel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
