---
op: cloud_select
dim: 3d
category: cloud
in: cloud
out: cloud
gpu: なし
examples: [merge_scans_and_find_dent, select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cloud_select — 3D `cloud` op

- **データ種**: `cloud` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_select(cloud: 'Any', condition: 'Any', *, missing: 'str' = 'drop', k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None, up: 'Sequence[float]' = (0.0, 0.0, 1.0)) -> 'dict'` (実装を直接呼ぶなら `import cloudsel; cloudsel.cloud_select(cloud: 'Any', condition: 'Any', *, missing: 'str' = 'drop', k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None, up: 'Sequence[float]' = (0.0, 0.0, 1.0)) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_select")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Select points by a condition on their values, for example ``"height > 0.1 and curvature < 0.01"``.

Parameters
----------
cloud : dict or array (N, 3)
    A cloud (see ``cloud_make``) or plain points.
condition : str
    A condition on the names of :data:`CLOUD_ITEMS` and on the attributes of the cloud: ``"label == 3"``,
    ``"slope_deg < 10 and z in [0, 0.5]"``, ``"not outlier(plane_distance, 5)"``, ``"bottom(point_distance, 100)"``.
    The language is described in :mod:`selectcond`; row numbers in ``like`` and ``nearest`` are rows of ``cloud``.
missing : str
    A point without a value that the condition needs is dropped (``"drop"``, default), kept (``"keep"``) or refused
    (``"error"``); it is listed in ``undecided`` in any case.
k, radius, reference, up
    As in :func:`cloud_features`.

Returns
-------
dict
    The cloud of the selected points with all their values, ``index`` (their rows in the first cloud), and:
    ``keep`` (yes/no for each point of the input), ``dropped`` and ``undecided`` (numbers in the first cloud),
    ``dropped_share`` (0 to 1), ``reasons`` (texts for the first 1000 dropped points), ``condition``, ``notes``.
    A cloud with no points gives an empty selection (reason: a selection may be empty).

Examples
--------
    >>> r = cloud_select([(0, 0, 0), (0, 0, 2), (1, 0, 3)], "z > 1 and x < 0.5")
    >>> r["index"].tolist(), r["reasons"]
    ([1], ['z = 0 (asked: z > 1)', 'x = 1 (asked: x < 0.5)'])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`
- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_remove_outliers](cloud_remove_outliers.md) · [cloud_select_in](cloud_select_in.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudsel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
