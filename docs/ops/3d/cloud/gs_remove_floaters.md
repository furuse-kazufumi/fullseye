---
op: gs_remove_floaters
dim: 3d
category: cloud
in: table
out: table
gpu: なし
examples: [select_gaussians]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# gs_remove_floaters — 3D `cloud` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.gs_remove_floaters(gs: 'Mapping[str, Any]', *, large: 'Optional[float]' = 10.0, needle: 'Optional[float]' = 30.0, alone: 'Optional[float]' = 10.0, faint: 'Optional[float]' = 0.02, k: 'int' = 8) -> 'dict'` (実装を直接呼ぶなら `import gssel; gssel.gs_remove_floaters(gs: 'Mapping[str, Any]', *, large: 'Optional[float]' = 10.0, needle: 'Optional[float]' = 30.0, alone: 'Optional[float]' = 10.0, faint: 'Optional[float]' = 0.02, k: 'int' = 8) -> 'dict'`、台帳から引くなら `ops3d.get("gs_remove_floaters")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Remove Gaussians that float in front of a scene: far larger than those around them, needles, alone, almost invisible.

Each one is compared with its neighbours (first the faint, the needles and the lonely are dropped, then the large ones
among those that are left, until none is found), not with the whole scene, so a coarse background or a field of stars stays
although its Gaussians are larger and further apart than those of the object. Draw the result with ``gs_render`` at
the same camera as before and compare.

Parameters
----------
gs : dict
    From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.
large : float or None
    Drops a Gaussian whose ``length`` is more than ``large`` times the median length of its ``k`` nearest neighbours,
    and whose neighbours are further away than half its length. A large one that lies among many small ones fills a
    surface and stays.
needle : float or None
    Drops one with ``elongation`` above this that is also 3 times as long as its neighbours.
alone : float or None
    Drops one whose ``gap`` (distance to the neighbours in units of its own length) is more than ``alone`` times the
    median gap of the scene.
faint : float or None
    Drops one with an ``opacity`` below this.
k : int
    Number of neighbours. ``None`` for a limit switches that rule off.

Returns
-------
dict
    As :func:`gs_select`, and ``why``: how many Gaussians each rule dropped (one can break several).

Examples
--------
    >>> r = np.random.default_rng(0)
    >>> gs = {"xyz": np.vstack([r.random((200, 3)), [(9, 9, 9)]]), "scale": np.full((201, 3), 0.02),
    ...       "rot": np.tile([1.0, 0, 0, 0], (201, 1)), "rgb": np.full((201, 3), 0.5), "opacity": np.full(201, 0.9)}
    >>> gs_remove_floaters(gs)["dropped"].tolist()
    [200]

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
