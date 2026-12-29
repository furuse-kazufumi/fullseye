---
op: cylinder_from_edges
dim: 3d
category: curvilinear
in: 
out: table
gpu: なし
examples: [label_flatten_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# cylinder_from_edges — 3D `curvilinear` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.cylinder_from_edges(edge_lines, K, radius_mm, *, dist=None, label_down=None)` (実装を直接呼ぶなら `import labelflatten; labelflatten.cylinder_from_edges(edge_lines, K, radius_mm, *, dist=None, label_down=None)`、台帳から引くなら `ops3d.get("cylinder_from_edges")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

写真に写った円柱(缶・瓶・筒)の左右の縁から、円柱の軸がどこを通るかを求める。

The cylinder's axis from its two outline edges in the photo -> dict (``axis_point_mm``: the axis point
nearest the camera, ``axis_dir_mm``: unit direction, ``distance_mm``, ``half_angle_deg``: half the angle the
cylinder fills, ``position_sd_mm``, ``notes`` and the rest below). Each edge is ``(row0, col0, row1, col1)`` or (n, 2) points (row, col) along it.
Refused when the edges cross between their end points or are the same line. ``dist`` (k1, k2, p1, p2[, k3]): the lens
distortion, taken out of the edges' points (an edge bent by the lens is not straight: give points near its
middle or a photo already undistorted).

``axis_dir_mm`` runs down in the photo, or to the right for a lying part, so that the flat picture is upright when the
label is upright in the photo. ``label_down`` (rows, columns) gives another way: (-1, 0) for a part photographed upside down,
(0, -1) for a lying one whose top is on the right. A note asks for it when the axis runs near the diagonal.

With ``measure_pos``, build one array of ``(edge['row'], edge['col'])`` pairs for each outline.
``measure_pos`` の戻り値から、輪郭ごとに ``(edge['row'], edge['col'])`` の配列を作る。
Give several points along each edge (8 or more), in any order. With
8 or more, points off the line of the others are left out; ``edge_points_used`` has (used, given) for each edge and
``edge_sd_px`` the scatter of the used ones. ``s_range_mm`` is the length along the axis that the edges cover, for
:func:`cylinder_flatten`.

``position_sd_mm``: how far the scatter of the edge points moves positions on the flat picture (one standard
deviation at the worst place within ``s_range_mm`` up to 70 degrees of obliquity, and between the ends of the edges, a common shift taken out; from leaving one point out at a time, made larger when
neighbouring points err together); a note when it is above 0.5 % of the radius; ``None`` with fewer than 3 points.
A common edge bias can shift the axis by much more than this scatter estimate. Check the axis against a known
dimension with your camera and edge detector. 輪郭点に共通の偏りがあると軸のずれはこの推定値より大きくなる。
使用するカメラと輪郭検出器で既知の寸法と照合する。
It does not know a wrong radius, ``K`` or ``dist``. ``focal_1pct_mm``: how far a focal length 1 % off would move
positions: about 0.1 % of the radius seen straight on, 0.8 % from 60 degrees above with 70 mm of edge at 250 mm (radius 33 mm),
more with longer edges or nearer (1.6 % in one such view).

Measured on simulated edges (0.2 px noise, 15 points each): positions good to 0.1 % of the radius for 33 mm at 250 mm,
1 % for 10 mm seen from above. A cylinder that fills few pixels, or noisy edge points, can give less precise fits.

呼び出し例 / call example::

    import labelflatten
    K = [[3000, 0, 800], [0, 3000, 600], [0, 0, 1]]
    left = [(200, 401), (600, 401), (1000, 401)]                 # (row, column) along each edge
    right = [(200, 1199), (600, 1199), (1000, 1199)]
    can = labelflatten.cylinder_from_edges([left, right], K, 33.0)
    assert abs(can["distance_mm"] - 250) < 1

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [label_flatten_inspect](../../../../examples_3d/label_flatten_inspect.py) — `py -3.11 examples_3d/label_flatten_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`curvilinear`)

[polar_unwrap](polar_unwrap.md) · [cylinder_unwrap](cylinder_unwrap.md) · [surface_from_edges](surface_from_edges.md) · [cylinder_flatten](cylinder_flatten.md) · [cone_flatten](cone_flatten.md) · [cylinder_stitch](cylinder_stitch.md) · [fit_zernike](fit_zernike.md)

---
*Provenance: labelflatten.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
