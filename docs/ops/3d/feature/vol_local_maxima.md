---
op: vol_local_maxima
dim: 3d
category: feature
in: voxel
out: points
gpu: あり(許可リスト)
examples: [molecule_atom_count, vessel_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# vol_local_maxima — 3D `feature` op

- **データ種**: `voxel` → `points`
- **呼び出し**: `import fullseye as fs; fs.ledger.vol_local_maxima(vol, min_distance, threshold=None)` (実装を直接呼ぶなら `import volops; volops.vol_local_maxima(vol, min_distance, threshold=None)`、台帳から引くなら `ops3d.get("vol_local_maxima")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(16,777,216 画素)以上で GPU を選ぶ

## 使い方

3-D local-maxima (peak) detection.

A voxel is a peak if it equals the maximum over a cubic neighbourhood of
half-width ``min_distance`` (side ``2*min_distance + 1``) **and** that
neighbourhood is not flat (its max strictly exceeds its min, so a constant
region yields no peaks). Pass *threshold* to additionally require
``vol >= threshold`` (drop weak peaks in noise).

Returns an ``(N, 3)`` int array of ``(z, y, x)`` peak coordinates. Uses only
``scipy.ndimage.maximum_filter`` / ``minimum_filter`` (no skimage).

Empty input (``vol`` with 0 elements) raises ``ValueError``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [molecule_atom_count](../../../../examples_3d/molecule_atom_count.py) — `py -3.11 examples_3d/molecule_atom_count.py`
- [vessel_metrology](../../../../examples_3d/vessel_metrology.py) — `py -3.11 examples_3d/vessel_metrology.py`

## 型が繋がる次の op(`points` を入力に取れる)

[points_to_voxel](../transform/points_to_voxel.md) · [gaussians_to_voxel](../transform/gaussians_to_voxel.md) · [estimate_point_normals](../transform/estimate_point_normals.md) · [to_points](../transform/to_points.md) · [match_points_ncc](../match_localize/match_points_ncc.md) · [match_pca](../match_pose/match_pca.md) · [find_surface_pose](../match_pose/find_surface_pose.md) · [ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md)

## 同カテゴリ(`feature`)

[sobel3d](sobel3d.md) · [hessian3d](hessian3d.md) · [curvature_maps](curvature_maps.md) · [edt_jfa](edt_jfa.md) · [edt_jfa_vector](edt_jfa_vector.md) · [vol_frangi](vol_frangi.md) · [vol_local_std](vol_local_std.md) · [vol_local_thickness](vol_local_thickness.md)

---
*Provenance: volops.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
