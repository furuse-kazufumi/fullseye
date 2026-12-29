---
op: cloud_select_in
dim: 3d
category: cloud
in: cloud
out: cloud
gpu: なし
examples: [merge_scans_and_find_dent, select_gaussians]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cloud_select_in — 3D `cloud` op

- **データ種**: `cloud` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_select_in(cloud: 'Any', *, box: 'Optional[Sequence[float]]' = None, tilted_box: 'Optional[Mapping[str, Any]]' = None, sphere: 'Optional[Sequence[float]]' = None, cylinder: 'Optional[Sequence[float]]' = None, plane: 'Optional[Sequence[float]]' = None, polygon: 'Any' = None, z_range: 'Optional[Sequence[float]]' = None, outside: 'bool' = False) -> 'dict'` (実装を直接呼ぶなら `import cloudsel; cloudsel.cloud_select_in(cloud: 'Any', *, box: 'Optional[Sequence[float]]' = None, tilted_box: 'Optional[Mapping[str, Any]]' = None, sphere: 'Optional[Sequence[float]]' = None, cylinder: 'Optional[Sequence[float]]' = None, plane: 'Optional[Sequence[float]]' = None, polygon: 'Any' = None, z_range: 'Optional[Sequence[float]]' = None, outside: 'bool' = False) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_select_in")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Select the points inside a box, a tilted box, a sphere, a cylinder or a polygon seen from above, or beside a plane.

Exactly one shape is given. The border counts as inside.

Parameters
----------
cloud : dict or array (N, 3)
    A cloud (see ``cloud_make``) or plain points.
box : (x_min, y_min, z_min, x_max, y_max, z_max)
    A box along the axes; ``inf`` leaves a side open.
tilted_box : dict
    The answer of ``obb`` or ``smallest_box3``, or ``{"center", "axes", "extents"}`` (one axis per column, half
    lengths).
sphere : (x, y, z, radius)
    A ball.
cylinder : (x1, y1, z1, x2, y2, z2, radius)
    A cylinder from the middle of one end to the middle of the other.
plane : (a, b, c, d)
    The side where ``a x + b y + c z + d >= 0``.
polygon : array (M, 2)
    Corners (x, y) of a polygon seen from above (along z), with ``z_range=(z_min, z_max)`` if the height matters.
z_range : (z_min, z_max)
    Only together with ``polygon``.
outside : bool
    Take the points that are not inside.

Returns
-------
dict
    The cloud of the selected points with all their values and ``index``, ``keep``, ``dropped``, ``undecided``
    (empty) and ``dropped_share`` as in :func:`cloud_select`.
    A cloud with no points gives an empty selection (reason: a selection may be empty).

Examples
--------
    >>> cloud_select_in([(0, 0, 0), (2, 0, 0), (0, 5, 0)], box=(-1, -1, -1, 3, 1, 1))["index"].tolist()
    [0, 1]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`
- [select_gaussians](../../../../examples_3d/select_gaussians.py) — `py -3.11 examples_3d/select_gaussians.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md)

---
*Provenance: cloudsel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
