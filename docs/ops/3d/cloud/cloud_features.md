---
op: cloud_features
dim: 3d
category: cloud
in: cloud
out: table
gpu: なし
examples: [merge_scans_and_find_dent]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# cloud_features — 3D `cloud` op

- **データ種**: `cloud` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_features(cloud: 'Any', names: 'Union[str, Iterable[str], None]' = None, *, k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None, up: 'Sequence[float]' = (0.0, 0.0, 1.0)) -> 'dict'` (実装を直接呼ぶなら `import cloudsel; cloudsel.cloud_features(cloud: 'Any', names: 'Union[str, Iterable[str], None]' = None, *, k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None, up: 'Sequence[float]' = (0.0, 0.0, 1.0)) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_features")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure every point of a cloud: a table with one value per point for each name.

Parameters
----------
cloud : dict or array (N, 3)
    A cloud (see ``cloud_make``) or plain points.
names : str or list of str, optional
    The values wanted, see :data:`CLOUD_ITEMS`, or attributes of the cloud. Default: all that can be computed with
    what is given (that takes longer: only what is asked for is computed).
k : int
    Neighbours used for ``neighbor_distance``, ``curvature``, ``planarity``, ``linearity``, ``scattering`` and
    ``slope_deg``.
radius : float, optional
    For ``neighbors``, the number of other points within it.
reference : dict, optional
    What to measure distances from: ``{"plane": (a, b, c, d)}`` for ``height`` and ``plane_distance``; ``"point"``
    (x, y, z), ``"line"`` (point, direction), ``"sphere"`` (centre, radius), ``"cylinder"`` (point on the axis,
    direction, radius), ``"cloud"`` or ``"mesh"`` (vertices, faces).
up : (x, y, z)
    The upward direction, for ``slope_deg``.

Returns
-------
dict
    Name → array (N,). A value that does not exist is ``nan``.
    A cloud with no points gives an empty table (reason: a selection may be empty).

Examples
--------
    >>> t = cloud_features([(0, 0, 0), (0, 0, 3), (4, 0, 0)], ["height", "nearest_distance"],
    ...                    reference={"plane": (0, 0, 1, -1)})
    >>> t["height"].tolist(), t["nearest_distance"].tolist()
    ([-1.0, 2.0, -1.0], [3.0, 3.0, 4.0])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudsel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
