---
op: gs_to_cloud
dim: 3d
category: cloud
in: table
out: cloud
gpu: なし
examples: [select_gaussians]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# gs_to_cloud — 3D `cloud` op

- **データ種**: `table` → `cloud`
- **呼び出し**: `import fullseye as fs; fs.ledger.gs_to_cloud(gs: 'Mapping[str, Any]') -> 'dict'` (実装を直接呼ぶなら `import gssel; gssel.gs_to_cloud(gs: 'Mapping[str, Any]') -> 'dict'`、台帳から引くなら `ops3d.get("gs_to_cloud")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The centres of Gaussians as a point cloud with base colour, normal, opacity and sizes.

Parameters
----------
gs : dict
    From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.

Returns
-------
dict
    A cloud (see ``cloud_make``): ``normals`` are the directions of the shortest axes (``nan`` where there is none),
    ``attributes`` hold ``opacity``, ``length``, ``breadth``, ``thickness``, ``elongation``, ``flatness``. A cloud cannot
    be turned back into Gaussians, ``notes`` says what is missing; select on the cloud and use ``gs_take(gs, keep)``.

Examples
--------
    >>> gs = {"xyz": np.eye(3), "scale": np.array([[3, 2, 1.0]] * 3), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3),
    ...       "opacity": np.array([0.1, 0.5, 0.9])}
    >>> c = gs_to_cloud(gs)
    >>> c["normals"][0].tolist(), c["attributes"]["flatness"][0].item()
    ([0.0, 0.0, 1.0], 2.0)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_gaussians](../../../../examples_3d/select_gaussians.py) — `py -3.11 examples_3d/select_gaussians.py`

## 型が繋がる次の op(`cloud` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md)

---
*Provenance: gssel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
