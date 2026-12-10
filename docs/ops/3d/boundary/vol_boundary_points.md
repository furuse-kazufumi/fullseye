---
op: vol_boundary_points
dim: 3d
category: boundary
in: voxel
out: points
gpu: あり(許可リスト)
examples: [roi_domain_boundary]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# vol_boundary_points — 3D `boundary` op

- **データ種**: `voxel` → `points`
- **呼び出し**: `import fullseye as fs; fs.ledger.vol_boundary_points(vol_binary, spacing=None, connectivity=6, origin=(0, 0, 0))` (実装を直接呼ぶなら `import volops; volops.vol_boundary_points(vol_binary, spacing=None, connectivity=6, origin=(0, 0, 0))`、台帳から引くなら `ops3d.get("vol_boundary_points")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(16,777,216 画素)以上で GPU を選ぶ

## 使い方

Boundary shell as an ``(N, 3)`` point cloud in ``(z, y, x)`` order.

The bridge from the voxel world to the point-cloud world at minimal memory:
only the *surface* voxels of the mask become points (inner boundary, see
:func:`vol_boundary`), so a solid object of a million voxels typically
yields a few tens of thousands of points — ready for ``fit_sphere3`` /
``smallest_box3`` / ``register_fpfh`` and friends without ever materialising
the full grid as points.

Coordinates are ``(index + origin) * spacing`` per axis: pass *spacing*
``(sz, sy, sx)`` (or a :class:`volio.VolumeMeta`) for physical millimetre
coordinates, and pass the offset returned by :func:`vol_crop_domain` as
*origin* so points from a cropped volume land in the uncropped frame
(*origin* is in **voxel units** — it is added to the index *before* the
spacing multiply; it must be finite, and may be fractional for a subvoxel
shift). An empty mask returns an empty ``(0, 3)`` array (a valid question
with a valid empty answer — unlike a crop, which needs a box to exist).

Returns an ``(N, 3)`` float64 array, rows ordered z-major (deterministic).

Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [roi_domain_boundary](../../../../examples_3d/roi_domain_boundary.py) — `py -3.11 examples_3d/roi_domain_boundary.py`

## 型が繋がる次の op(`points` を入力に取れる)

[points_to_voxel](../transform/points_to_voxel.md) · [gaussians_to_voxel](../transform/gaussians_to_voxel.md) · [estimate_point_normals](../transform/estimate_point_normals.md) · [to_points](../transform/to_points.md) · [match_points_ncc](../match_localize/match_points_ncc.md) · [match_pca](../match_pose/match_pca.md) · [find_surface_pose](../match_pose/find_surface_pose.md) · [ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md)

## 同カテゴリ(`boundary`)

[vol_boundary](vol_boundary.md)

---
*Provenance: volops.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
