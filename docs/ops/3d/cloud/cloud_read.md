---
op: cloud_read
dim: 3d
category: cloud
in: 
out: cloud
gpu: なし
examples: [select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# cloud_read — 3D `cloud` op

- **データ種**: `なし` → `cloud`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_read(path: 'str', *, missing: 'str' = 'drop') -> 'dict'` (実装を直接呼ぶなら `import cloudio; cloudio.cloud_read(path: 'str', *, missing: 'str' = 'drop') -> 'dict'`、台帳から引くなら `ops3d.get("cloud_read")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Read a point cloud file with every value it holds: normals, colours, labels, intensity, any other column.

Parameters
----------
path : str
    ``.ply``, ``.pcd`` (ascii, binary, binary_compressed), ``.npz``; ``.las`` / ``.laz`` (needs laspy), ``.e57``
    (needs pye57); ``.xyz``, ``.txt``, ``.pts``, ``.asc``, ``.npy`` with x y z or x y z r g b. Further
    columns of a text file become ``column_4``, ...
missing : str
    Depth cameras store a point without coordinates (``nan``) where they saw nothing. ``"drop"`` (default) leaves
    these out, ``index`` then holds the row in the file; ``"error"`` refuses the file.

Returns
-------
dict
    A cloud, see :func:`cloud_make`. A column of several values becomes ``name_0``, ``name_1``, …
    ``notes`` lists what a cloud cannot hold (faces, the grid of an organised file). A viewpoint in the file is
    returned as ``pose``; the coordinates are not moved.

Examples
--------
    >>> import os, tempfile
    >>> path = os.path.join(tempfile.mkdtemp(), "a.ply")
    >>> _ = cloud_write(cloud_make([(0, 0, 0), (1, 2, 3)], attributes={"label": [4, 5]}), path)
    >>> cloud_read(path)["attributes"]["label"].tolist()
    [4, 5]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudio.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
