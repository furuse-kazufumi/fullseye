---
op: cloud_make
dim: 3d
category: cloud
in: points
out: cloud
gpu: なし
examples: [merge_scans_and_find_dent, select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# cloud_make — 3D `cloud` op

- **データ種**: `points` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_make(points: 'Any', *, normals: 'Any' = None, colors: 'Any' = None, attributes: 'Optional[Mapping[str, Any]]' = None, pose: 'Optional[Mapping[str, Any]]' = None, unit: 'Optional[str]' = None) -> 'dict'` (実装を直接呼ぶなら `import cloudio; cloudio.cloud_make(points: 'Any', *, normals: 'Any' = None, colors: 'Any' = None, attributes: 'Optional[Mapping[str, Any]]' = None, pose: 'Optional[Mapping[str, Any]]' = None, unit: 'Optional[str]' = None) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_make")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Build a point cloud that carries values: normals, colours, and any named value per point.

Parameters
----------
points : array (N, 3) or dict or tuple
    Coordinates x, y, z; or what another function returned: a cloud, ``mesh_read_ply`` (``vertices``), ``e57_read``,
    ``prepare_object_model_3d``, or the pair ``(points, attributes)`` of ``read_las`` / ``read_pcd``. The arguments
    below are then added to it. Faces are not carried; ``notes`` says how many there were.
normals : array (N, 3), optional
    Surface direction at each point, kept as given.
colors : array (N, 3), optional
    Red, green, blue in 0..1, or whole numbers of 8 or 16 bits (kept as a share of 255 or 65535).
attributes : dict, optional
    Name → one value per point, for example ``{"label": labels, "intensity": i}``.
pose : dict, optional
    ``{"rotation": (3, 3), "translation": (3,)}``. It is carried along; the coordinates are not moved.
unit : str, optional
    Unit of the coordinates, such as ``"mm"``. It is never guessed.

Returns
-------
dict
    The cloud: ``points``, ``attributes`` and those of ``normals``, ``colors``, ``index``, ``pose``, ``unit``,
    ``notes`` that there are. An empty input (``points`` with no rows) returns an empty cloud (reason: a view
    without any point is an ordinary case).

Examples
--------
    >>> c = cloud_make([(0, 0, 0), (1, 0, 0)], attributes={"label": [3, 4]}, unit="mm")
    >>> sorted(c), c["attributes"]["label"].tolist()
    (['attributes', 'points', 'unit'], [3, 4])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`
- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

## 同カテゴリ(`cloud`)

[cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudio.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
