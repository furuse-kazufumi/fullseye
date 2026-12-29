---
op: cloud_select_near
dim: 3d
category: cloud
in: cloud × points
out: cloud
gpu: なし
examples: [merge_scans_and_find_dent]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cloud_select_near — 3D `cloud` op

- **データ種**: `cloud × points` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_select_near(cloud: 'Any', to: 'Any', *, distance: 'Optional[float]' = None, count: 'Optional[int]' = None, outside: 'bool' = False) -> 'dict'` (実装を直接呼ぶなら `import cloudsel; cloudsel.cloud_select_near(cloud: 'Any', to: 'Any', *, distance: 'Optional[float]' = None, count: 'Optional[int]' = None, outside: 'bool' = False) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_select_near")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Select the points nearest to something: within a distance of points, of another cloud or of a mesh, or the k nearest.

Parameters
----------
cloud : dict or array (N, 3)
    A cloud (see ``cloud_make``) or plain points.
to : (x, y, z), array (M, 3), dict or tuple
    One point, several points, a cloud, or a mesh ``(vertices, faces)``.
distance : float
    The points at most this far away (from the nearest one of several).
count : int
    The ``count`` nearest points; of equally near ones those that come first. Together with ``distance``: at most
    that many.
outside : bool
    With ``distance``: the points further away than that.

Returns
-------
dict
    The cloud of the selected points with all their values, ``distance`` (of each selected point) and ``index``,
    ``keep``, ``dropped``, ``undecided`` (empty), ``dropped_share`` as in :func:`cloud_select`.
    A cloud with no points gives an empty selection (reason: a selection may be empty).

Examples
--------
    >>> r = cloud_select_near([(0, 0, 0), (0, 0, 3), (0, 4, 0)], (0, 0, 1), count=2)
    >>> r["index"].tolist(), r["distance"].tolist()
    ([0, 1], [1.0, 2.0])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md)

---
*Provenance: cloudsel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
