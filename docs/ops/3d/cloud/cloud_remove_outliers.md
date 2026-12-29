---
op: cloud_remove_outliers
dim: 3d
category: cloud
in: cloud
out: cloud
gpu: なし
examples: [select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# cloud_remove_outliers — 3D `cloud` op

- **データ種**: `cloud` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_remove_outliers(cloud: 'Any', limit: 'float' = 5.0, *, measure: 'str' = 'neighbor_distance', side: 'str' = 'high', group: 'Optional[str]' = None, k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None) -> 'dict'` (実装を直接呼ぶなら `import cloudsel; cloudsel.cloud_remove_outliers(cloud: 'Any', limit: 'float' = 5.0, *, measure: 'str' = 'neighbor_distance', side: 'str' = 'high', group: 'Optional[str]' = None, k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_remove_outliers")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Remove the points whose distance is far from the usual one, judged by median and MAD.

Without further arguments these are the stray points: their mean distance to the ``k`` nearest points is more than
``limit`` MAD above the median (MAD: the median distance from the median). With ``measure="plane_distance"`` and a
``reference`` plane they are the points off that plane, and so on.

Parameters
----------
cloud : dict or array (N, 3)
    A cloud (see ``cloud_make``) or plain points.
limit : float
    How many MAD are allowed. Smaller removes more.
measure : str
    The value that is judged: a name of :data:`CLOUD_ITEMS` or an attribute of the cloud.
side : str
    ``"high"`` (default), ``"low"`` or ``"both"``: which side of the median is judged.
group : str, optional
    An attribute such as ``"label"``: each group is judged by its own median. Use it when the groups have different
    densities.
k, radius, reference
    As in :func:`cloud_features`.

Returns
-------
dict
    As :func:`cloud_select`; ``keep`` marks the good points of the input. ``groups`` lists ``rows``, ``median``,
    ``mad`` and ``outliers`` of each group (one in all without ``group``). Where the MAD is 0 or a group has fewer
    than 5 points nothing is judged or removed, and ``notes`` says so.
    A cloud with no points gives an empty selection (reason: a selection may be empty).

Examples
--------
    >>> import numpy as np
    >>> p = np.random.default_rng(0).random((500, 3))
    >>> r = cloud_remove_outliers(np.vstack([p, [(9, 9, 9)]]), 8)
    >>> r["dropped"].tolist()
    [500]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_select_in](cloud_select_in.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md)

---
*Provenance: cloudsel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
