---
op: cloud_merge
dim: 3d
category: cloud
in: cloud × cloud
out: cloud
gpu: なし
examples: [merge_scans_and_find_dent]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# cloud_merge — 3D `cloud` op

- **データ種**: `cloud × cloud` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_merge(clouds: 'Any', other: 'Any' = None) -> 'dict'` (実装を直接呼ぶなら `import cloudio; cloudio.cloud_merge(clouds: 'Any', other: 'Any' = None) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_merge")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Several clouds in one, with every value they have and a value ``source`` that says where a point came from.

Parameters
----------
clouds : list
    Clouds or (N, 3) arrays, in one coordinate system.
other : cloud, optional
    For two clouds: ``cloud_merge(a, b)`` is ``cloud_merge([a, b])``.

Returns
-------
dict
    The cloud. ``attributes["source"]`` is the position in the list, ``index`` the number the point had there;
    only the two together name a point. Clouds that were merged before keep their parts apart: the parts are
    numbered on, and ``notes`` says which numbers they have now. Where a cloud lacks a value that another one has,
    it is ``nan`` (``notes`` says so); for whole numbers, yes/no and text there is no such value and the call is
    refused. Different units or poses are refused.
    An empty list gives an empty cloud (reason: nothing to join is not an error).

Examples
--------
    >>> m = cloud_merge([[(0, 0, 0)], cloud_take([(1, 1, 1), (2, 2, 2)], [1])])
    >>> m["attributes"]["source"].tolist(), m["index"].tolist()
    ([0, 1], [0, 1])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md) · [cloud_select_in](cloud_select_in.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudio.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
