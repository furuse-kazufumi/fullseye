---
op: gs_features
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

# gs_features — 3D `cloud` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.gs_features(gs: 'Mapping[str, Any]', names: 'Union[str, Iterable[str], None]' = None, *, k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None, up: 'Sequence[float]' = (0.0, 0.0, 1.0)) -> 'dict'` (実装を直接呼ぶなら `import gssel; gssel.gs_features(gs: 'Mapping[str, Any]', names: 'Union[str, Iterable[str], None]' = None, *, k: 'int' = 16, radius: 'Optional[float]' = None, reference: 'Optional[Mapping[str, Any]]' = None, up: 'Sequence[float]' = (0.0, 0.0, 1.0)) -> 'dict'`、台帳から引くなら `ops3d.get("gs_features")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure every Gaussian: size, shape, opacity, base colour, direction, neighbours, clump. A table of one value each.

Parameters
----------
gs : dict
    From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.
names : str or list of str, optional
    Names of :data:`GS_ITEMS`, or of ``cloudsel.CLOUD_ITEMS`` for the centres (``height``, ``neighbors``, ...).
    Default: all of :data:`GS_ITEMS`, those of the clumps only with ``radius``.
k : int
    Neighbours for ``neighbor_distance`` and ``gap``.
radius : float, optional
    For ``neighbors`` (how many centres within it: the density) and for ``group`` and ``group_size``.
reference, up
    As in ``cloud_features``.

Returns
-------
dict
    Name → array (N,). A value that does not exist is ``nan``.

Examples
--------
    >>> gs = {"xyz": np.eye(3), "scale": np.array([[3, 2, 1.0]] * 3), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3),
    ...       "opacity": np.array([0.1, 0.5, 0.9])}
    >>> t = gs_features(gs, ["length", "elongation", "nz"])
    >>> t["length"].tolist(), t["elongation"].tolist(), t["nz"].tolist()
    ([3.0, 3.0, 3.0], [1.5, 1.5, 1.5], [1.0, 1.0, 1.0])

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
