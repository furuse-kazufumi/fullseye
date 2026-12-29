---
op: cable_shape
dim: 3d
category: soft_body
in: table
out: table
gpu: なし
examples: [cable_stiffness_camera]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cable_shape — 3D `soft_body` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cable_shape(cable, length_mm, holds, *, gravity=(0.0, 0.0, -1.0), forces=(), natural_radius_mm=None, natural_axis=(1.0, 0.0, 0.0), guess_mm=None, surfaces=(), elements=80, steps=20, other_starts=6) -> 'dict'` (実装を直接呼ぶなら `import softrod; softrod.cable_shape(cable, length_mm, holds, *, gravity=(0.0, 0.0, -1.0), forces=(), natural_radius_mm=None, natural_axis=(1.0, 0.0, 0.0), guess_mm=None, surfaces=(), elements=80, steps=20, other_starts=6) -> 'dict'`、台帳から引くなら `ops3d.get("cable_shape")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

電線・ホース・ひもを何か所かで持った時の止まった形を求め、曲げ半径・たるみ・張力・持つ力を返す。

The resting shape of a cable, hose or rod that is held at some places.

Args:
    cable: result of :func:`cable_properties`.
    length_mm: length between the first and the last point, without load.
    holds: a list of ``{"at_mm": s, "point_mm": (x, y, z), "direction": (x, y, z), "twist_deg": a}``; ``s`` is the distance along the cable from its
        start.  Without ``direction`` the cable can turn there like in an eye; without ``point_mm`` only the direction is held.
        With ``direction`` the cable is gripped.  ``twist_deg`` turns the grip about the cable, measured from the first grip carried over
        the shortest way; without it the cable may spin in that grip (the first grip always holds the spin).
    gravity: direction of gravity, ``None`` for none.
    forces: a list of ``{"at_mm": s, "force_n": (x, y, z)}``, for example a weight or a connector.
    natural_radius_mm: the cable is curved with this radius when nothing holds it (from the drum); ``natural_axis`` is the axis of that curve in the
        first grip's own frame (third axis = along the cable).
    guess_mm: points of a rough shape (M, 3) from start to end.  A long loose cable can rest in several shapes; this picks the one nearby.
    surfaces: things the cable cannot enter, without friction: ``{"shape": "plane", "point_mm", "normal"}`` (floor, wall),
        ``{"shape": "desk", "point_mm", "up", "out", "edge_radius_mm"}`` (a table top that ends at an edge; the point is on the edge, ``out`` points away
        from the table), ``{"shape": "drum", "point_mm", "axis", "radius_mm"}`` (pipe, reel, bending jig).  Points and holds are the middle line of
        the cable: a cable lying on a floor has its line half a diameter above it.
    elements: pieces of the first pass; the second pass has twice as many, and the difference gives the error estimate.
    steps: steps in which the holds go to their places.
    other_starts: from how many changed shapes (0 to 6: turned about the line between the ends, pushed sideways, with a loop) the search is
        repeated to see whether the cable can rest in another shape too.

Returns:
    ``points_mm (N,3)``, ``along_mm`` (distance from the start), ``directions (N,3)``, ``curvature_per_mm`` (N, 1 / bend radius, 0 where straight),
    ``min_bend_radius_mm`` (``None`` for a straight cable) with ``min_bend_radius_at_mm`` and ``radius_kept`` (``None`` without a limit in ``cable``), ``max_bend_moment_nmm``,
    ``tension_n`` (one per piece, negative = pushed), ``twist_deg`` (total turn about itself), ``sag_mm`` (largest distance below the line from first to last point, along
    gravity), ``slack_mm`` (length minus the distance between the ends), ``hold_force_n`` and ``hold_moment_nmm`` (what every hold does to the cable, in the order the
    holds were given, at ``hold_at_mm``), ``closest_mm`` (how near the cable comes to itself, ``None`` = never near) and ``touches_itself``, ``not_modelled``,
    ``force_imbalance_n``, ``shape_error_mm`` and ``min_radius_error_mm`` (estimates from the two passes), ``energy_nmm``, ``stable`` (always true: shapes that
    would jump away are left on the way).
    ``contacts``: one table per surface with ``force_n`` (on the cable), ``from_mm`` and ``to_mm`` (first and last place that touches), ``places_mm``,
    ``place_force_n`` and ``overlap_mm``.
    ``other_shapes``: ``found`` (how many different resting shapes the changed starts fell into), ``tried``, ``points_mm`` and ``extra_energy_nmm`` of each (energy
    above this shape; 0 = just as good, for example a column that buckles to the other side; negative = the other one is lower),
    ``not_settled`` (starts without a result),
    ``out_of_reach`` (shapes with other full turns between two grips), ``this_is_lowest`` (``None`` = not looked for) and ``note`` in words.
    Not finding another shape is no proof that there is none.

Raises:
    ValueError: the cable loses full turns between two grips (it coils up and would pass through itself), nothing holds the cable, a hold outside it, the holds are further apart than the cable is long, or no resting shape is found.

Not in the model: friction on the surfaces, contact of the cable with itself, and the strands of a real cable, which slide on each other (a stranded
cable is softer when bent far, and does not spring back fully).  The point of a contact is known to about half a cable or one piece length, whichever is
larger.  Checked against closed formulas; a thin steel strip measured by others (Belendez et al.) is met within 1.6 %.  Not compared with a real cable.

A cable that only lies on a desk and hangs over the edge lifts off behind the edge over about 1.4 times the overhang and drops nearly twice as far as one
that is clamped at the edge.

呼び出し例 / call example::

    import softrod
    wire = softrod.cable_properties(source="example value", diameter_mm=2, bend_nmm2=5000, mass_g_per_m=10)
    r = softrod.cable_shape(wire, 200, [{"at_mm": 0, "point_mm": (0, 0, 0), "direction": (1, 0, 0)}], elements=20, other_starts=2)
    assert 0 < -r["points_mm"][-1, 2] < 200 and r["other_shapes"]["found"] == 0

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cable_stiffness_camera](../../../../examples_3d/cable_stiffness_camera.py) — `py -3.11 examples_3d/cable_stiffness_camera.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`soft_body`)

[soft_solid_mesh](soft_solid_mesh.md) · [soft_box_mesh](soft_box_mesh.md) · [soft_material](soft_material.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_properties](cable_properties.md) · [cable_stiffness_from_shape](cable_stiffness_from_shape.md)

---
*Provenance: softrod.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
