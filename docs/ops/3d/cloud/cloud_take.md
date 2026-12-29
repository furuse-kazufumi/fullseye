---
op: cloud_take
dim: 3d
category: cloud
in: cloud × indices
out: cloud
gpu: なし
examples: [merge_scans_and_find_dent]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cloud_take — 3D `cloud` op

- **データ種**: `cloud × indices` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_take(cloud: 'Any', rows: 'Any') -> 'dict'` (実装を直接呼ぶなら `import cloudio; cloudio.cloud_take(cloud: 'Any', rows: 'Any') -> 'dict'`、台帳から引くなら `ops3d.get("cloud_take")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Some points of a cloud, with all their values and the number each had in the first cloud.

Parameters
----------
cloud : dict or array (N, 3)
    The cloud.
rows : array
    Row numbers of ``cloud``, in the wanted order; or one yes/no per point.

Returns
-------
dict
    The cloud with these points. ``index`` holds the row of each one in the first cloud, also after several
    selections in a row. A cloud with no points gives an empty cloud (reason: a selection may
    be empty).

Examples
--------
    >>> c = cloud_make([(0, 0, 0), (1, 0, 0), (2, 0, 0)], attributes={"label": [5, 6, 7]})
    >>> d = cloud_take(cloud_take(c, [True, False, True]), [1])
    >>> d["index"].tolist(), d["attributes"]["label"].tolist()
    ([2], [7])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md) · [cloud_select_in](cloud_select_in.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudio.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
