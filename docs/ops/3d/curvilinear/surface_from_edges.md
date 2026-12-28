---
op: surface_from_edges
dim: 3d
category: curvilinear
in: 
out: table
gpu: なし
examples: [cup_label_and_depth_holes]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# surface_from_edges — 3D `curvilinear` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.surface_from_edges(edge_lines, K, radius_mm, *, rim_points=None, dist=None, cone_sd=3.0, min_half_angle_deg=0.1, max_rim_oval_pct=4.0, label_down=None)` (実装を直接呼ぶなら `import labelflatten; labelflatten.surface_from_edges(edge_lines, K, radius_mm, *, rim_points=None, dist=None, cone_sd=3.0, min_half_angle_deg=0.1, max_rim_oval_pct=4.0, label_down=None)`、台帳から引くなら `ops3d.get("surface_from_edges")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

写真の左右の縁と口の円から、円柱か円すい(コップ)かを見分け、軸と半角を求める。

A cylinder, or a cone, from the two outline edges and, when given, points along one circular rim of radius
``radius_mm`` -> dict.

Without ``rim_points`` this is :func:`cylinder_from_edges`, and the notes say what one view cannot tell: a cone
has straight outline edges too, and the radius sets every length. With them, the rim fixes the axis, and each
edge's plane (through the camera) gives the half angle: a plane tangent to a cone holds its apex, so
``tan(alpha) = R (m . a) / (m . C)`` for the edge plane's normal ``m`` (turned so that ``m . C > 0``), the rim's centre ``C`` and the axis ``a``.
An ellipse is the picture of two circles, tipped towards the camera or away. Points all the way round a rim mean it
is seen whole, so the part lies behind it; with points along a part of it only, a note says when both fit.
The two edges give two values; their spread from leaving each edge point out in turn is the uncertainty.
Returns ``kind`` (``cylinder``, ``cone`` or ``unsure``), ``half_angle_deg`` (positive when the radius grows
along ``axis_dir_mm``), ``half_angle_sd_deg``, ``axis_point_mm`` (at the rim with a rim; the axis itself
is the edges' unless it is a cone), ``axis_dir_mm``,
``apex_mm`` and ``opening_dir`` (the way the radius grows; give both to :func:`cone_flatten`; cone only),
``rim`` (the rim fit), ``notes``. ``kind`` is ``cone`` when the half angle is more than
``cone_sd`` uncertainties from 0 and the two edges agree, ``unsure`` when they do not agree, when a cone of 1 degree or more is as
likely as a cylinder (little of the rim seen), or when the
rim fits a circle worse (``rim_rms_px``) than 1 px and three times the edges' scatter (``edge_rms_px``).
A rim out of round looks like a tilted circle, so a cylinder with an oval rim and a slight cone give the same
picture. ``oval_equivalent_pct`` (up to about 20; above that only "far more than an oval rim") is how much longer one way than the other a cylinder's rim would have to be to give
this half angle (with the rim seen 24, 35 or 45 degrees from above, 1 % reads as 0.03, 0.06 or 0.1 degrees). Below
``max_rim_oval_pct`` the answer is ``unsure`` (under ``min_half_angle_deg``, where it hardly matters,
``cylinder``), with a note. ``s_range_mm`` is the length the edges cover, from the rim's centre. ``label_down`` as in :func:`cylinder_from_edges`.

呼び出し例 / call example::

    import labelflatten
    K = [[3000, 0, 800], [0, 3000, 600], [0, 0, 1]]
    edges = [(200, 401, 1000, 401), (200, 1199, 1000, 1199)]
    part = labelflatten.surface_from_edges(edges, K, 33.0)       # no rim given: a cylinder, with a note
    assert part["kind"] == "cylinder"

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cup_label_and_depth_holes](../../../../examples_3d/cup_label_and_depth_holes.py) — `py -3.11 examples_3d/cup_label_and_depth_holes.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`curvilinear`)

[polar_unwrap](polar_unwrap.md) · [cylinder_unwrap](cylinder_unwrap.md) · [cylinder_from_edges](cylinder_from_edges.md) · [cylinder_flatten](cylinder_flatten.md) · [cone_flatten](cone_flatten.md) · [cylinder_stitch](cylinder_stitch.md) · [fit_zernike](fit_zernike.md)

---
*Provenance: labelflatten.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
