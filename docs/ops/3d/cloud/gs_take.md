---
op: gs_take
dim: 3d
category: cloud
in: table × indices
out: table
gpu: なし
examples: [select_gaussians]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.8  # fullseye lib version this note was generated for
---

# gs_take — 3D `cloud` op

- **データ種**: `table × indices` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.gs_take(gs: 'Mapping[str, Any]', rows: 'Any') -> 'dict'` (実装を直接呼ぶなら `import gssel; gssel.gs_take(gs: 'Mapping[str, Any]', rows: 'Any') -> 'dict'`、台帳から引くなら `ops3d.get("gs_take")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The chosen Gaussians with everything they carry: rotation, higher colour terms, every column of the file.

Parameters
----------
gs : dict
    From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.
rows : array
    Row numbers, or one yes/no per Gaussian (such as ``keep`` of a selection).

Returns
-------
dict
    The same form as ``gs``, with ``index``: the rows in the first gs, also after several selections in a row.

Examples
--------
    >>> gs = {"xyz": np.eye(3), "scale": np.ones((3, 3)), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3),
    ...       "opacity": np.array([0.1, 0.5, 0.9])}
    >>> gs_take(gs, [2])["opacity"].tolist()
    [0.9]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_gaussians](../../../../examples_3d/select_gaussians.py) — `py -3.11 examples_3d/select_gaussians.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_points](cloud_points.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md)

---
*Provenance: gssel.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
