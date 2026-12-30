---
op: cloud_write
dim: 3d
category: cloud
in: cloud
out: table
gpu: なし
examples: [select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# cloud_write — 3D `cloud` op

- **データ種**: `cloud` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_write(cloud: 'Any', path: 'str', *, double: 'Optional[bool]' = None) -> 'dict'` (実装を直接呼ぶなら `import cloudio; cloudio.cloud_write(cloud: 'Any', path: 'str', *, double: 'Optional[bool]' = None) -> 'dict'`、台帳から引くなら `ops3d.get("cloud_write")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Write a point cloud with every value it carries; what a format cannot hold is refused by name, never left out.

Parameters
----------
cloud : dict or array (N, 3)
    The cloud.
path : str
    ``.ply`` (binary), ``.pcd`` (binary) or ``.npz`` (preserves the cloud fields; coordinates retain float64 by default).
    NPZ はクラウドの各フィールドを保存する。座標は既定で float64、``double=False`` なら float32。
double : bool, optional
    Coordinates, and in ``.pcd`` the normals, as float64 (``True``) or float32 (``False``). Without it ``.ply`` and ``.npz`` get float64 and
    ``.pcd`` float32, which is what programs built on PCL expect. Rounding that moves a coordinate by more than a
    millionth of the size of the cloud gives a warning: that happens with survey coordinates far from the origin.

Returns
-------
dict
    ``path``, ``points`` (how many), ``columns`` (the names of the values written) and ``notes`` (what was rounded).
    Colours that came with 8 bits are written unchanged. Colours of 16 bits stay so in ``.ply`` and ``.npz``;
    finer ones are rounded to 8 bits with a warning, except in ``.npz``.

Examples
--------
    >>> import os, tempfile
    >>> r = cloud_write(cloud_make([(0, 0, 1)], normals=[(0, 0, 1)]), os.path.join(tempfile.mkdtemp(), "a.pcd"))
    >>> r["points"], r["columns"]
    (1, ['points', 'normals'])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudio.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
