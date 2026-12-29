---
op: cloud_points
dim: 3d
category: cloud
in: cloud
out: points
gpu: なし
examples: [merge_scans_and_find_dent]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cloud_points — 3D `cloud` op

- **データ種**: `cloud` → `points`
- **呼び出し**: `import fullseye as fs; fs.ledger.cloud_points(cloud: 'Any') -> 'np.ndarray'` (実装を直接呼ぶなら `import cloudio; cloudio.cloud_points(cloud: 'Any') -> 'np.ndarray'`、台帳から引くなら `ops3d.get("cloud_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The coordinates (N, 3) of a cloud, for every op that takes plain points.

Parameters
----------
cloud : dict
    A cloud, see :func:`cloud_make`.

Returns
-------
array (N, 3)
    x, y, z. A cloud with no points gives an empty array (reason: a selection may be empty).

Examples
--------
    >>> cloud_points(cloud_make([(1, 2, 3)], attributes={"label": [7]})).tolist()
    [[1.0, 2.0, 3.0]]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [merge_scans_and_find_dent](../../../../examples_3d/merge_scans_and_find_dent.py) — `py -3.11 examples_3d/merge_scans_and_find_dent.py`

## 型が繋がる次の op(`points` を入力に取れる)

[points_to_voxel](../transform/points_to_voxel.md) · [gaussians_to_voxel](../transform/gaussians_to_voxel.md) · [estimate_point_normals](../transform/estimate_point_normals.md) · [to_points](../transform/to_points.md) · [match_points_ncc](../match_localize/match_points_ncc.md) · [match_pca](../match_pose/match_pca.md) · [find_surface_pose](../match_pose/find_surface_pose.md) · [ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md)

## 同カテゴリ(`cloud`)

[cloud_make](cloud_make.md) · [cloud_take](cloud_take.md) · [cloud_merge](cloud_merge.md) · [cloud_read](cloud_read.md) · [cloud_write](cloud_write.md) · [cloud_features](cloud_features.md) · [cloud_select](cloud_select.md) · [cloud_remove_outliers](cloud_remove_outliers.md)

---
*Provenance: cloudio.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
