---
op: cone_flatten
dim: 3d
category: curvilinear
in: image2d
out: table
gpu: なし
examples: [cup_label_and_depth_holes]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cone_flatten — 3D `curvilinear` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cone_flatten(image, K, apex_mm, axis_dir_mm, half_angle_deg, *, mm_per_px, slant_range_mm, phi_range_deg=(-90.0, 90.0), dist=None, max_obliquity_deg=70.0, min_sampling=0.5, detail_mm=None, fill=nan, label_down=None)` (実装を直接呼ぶなら `import labelflatten; labelflatten.cone_flatten(image, K, apex_mm, axis_dir_mm, half_angle_deg, *, mm_per_px, slant_range_mm, phi_range_deg=(-90.0, 90.0), dist=None, max_obliquity_deg=70.0, min_sampling=0.5, detail_mm=None, fill=nan, label_down=None)`、台帳から引くなら `ops3d.get("cone_flatten")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

写真に写った円すい(コップ・漏斗)のラベルを、伸び縮みのない扇形の平らな絵に開く。

Open a cone's surface into its true flat shape (a sector of a ring), as a label printed flat and wrapped round
a cup lies -> dict like :func:`cylinder_flatten`.

The flat picture has the apex at the origin; ``x`` across, ``y`` along the line facing the camera
(``phi`` 0), both ``mm_per_px``. It is not mirrored, and upright when the label is upright in the photo (or runs down
along ``label_down``, (rows, columns), as in :func:`cylinder_from_edges`): for a cone that opens upwards in the photo (a
cup) the apex is below and ``y_mm`` is negative. ``slant_range_mm``: (near, far) distance from the apex along the surface.
``axis_dir_mm`` points from the apex into the cone (the way the radius grows). Pixels outside the sector are
flag 3. ``detail_mm``, ``fill`` and the values of a uint8 or uint16 photo as in :func:`cylinder_flatten`. Also returns ``rho_mm`` (distance from the apex on the surface) and ``phi_deg`` per pixel.

呼び出し例 / call example::

    import numpy as np
    import labelflatten
    K = [[1500, 0, 320], [0, 1500, 240], [0, 0, 1]]
    photo = np.random.default_rng(0).random((480, 640))
    flat = labelflatten.cone_flatten(photo, K, (0, 250, 260), (0, -1, 0), 7.0, mm_per_px=0.3, slant_range_mm=(230, 270))
    assert (flat["flags"] == 0).any()

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cup_label_and_depth_holes](../../../../examples_3d/cup_label_and_depth_holes.py) — `py -3.11 examples_3d/cup_label_and_depth_holes.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`curvilinear`)

[polar_unwrap](polar_unwrap.md) · [cylinder_unwrap](cylinder_unwrap.md) · [cylinder_from_edges](cylinder_from_edges.md) · [surface_from_edges](surface_from_edges.md) · [cylinder_flatten](cylinder_flatten.md) · [cylinder_stitch](cylinder_stitch.md) · [fit_zernike](fit_zernike.md)

---
*Provenance: labelflatten.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
