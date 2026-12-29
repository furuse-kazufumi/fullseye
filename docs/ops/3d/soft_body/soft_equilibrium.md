---
op: soft_equilibrium
dim: 3d
category: soft_body
in: table × table
out: table
gpu: なし
examples: [soft_ball_grip]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# soft_equilibrium — 3D `soft_body` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.soft_equilibrium(mesh, material, supports=(), loads=(), *, contacts=(), gravity_mm_s2=None, gravity_ramp=(0.0, 1.0), steps=1, max_stress_jump=0.35, tol=1e-09) -> 'dict'` (実装を直接呼ぶなら `import softbody; softbody.soft_equilibrium(mesh, material, supports=(), loads=(), *, contacts=(), gravity_mm_s2=None, gravity_ramp=(0.0, 1.0), steps=1, max_stress_jump=0.35, tol=1e-09) -> 'dict'`、台帳から引くなら `ops3d.get("soft_equilibrium")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

柔らかい物を支え・荷重・重さ・硬い相手との接触のもとで釣り合わせ、形・応力・力を返す。

The equilibrium of a soft body that is held in places and loaded.

Args:
    mesh: result of ``soft_solid_mesh`` or ``soft_box_mesh`` (``nodes`` in mm, ``tets``).
    material: result of :func:`soft_material`.
    supports: a list of ``{"where": place, "move_mm": (x, y, z)}``.  ``place`` is a box ``{"low_mm": (x, y, z), "high_mm": (x, y, z)}`` in the
        undeformed body (``None`` = no limit there; one of the two may be left out), or a function of the positions that returns true for the nodes that are held; a number moves
        them that far, ``None`` leaves the direction free (no friction).  ``move_mm`` may be a function ``positions -> (n, 3)`` with NaN for free.
    loads: a list of ``{"where": place, "force_n": (x, y, z)}``: a total force spread evenly over the outside triangles whose centre is
        selected; or ``"traction_mpa"``: a triple or a function ``(positions, normals) -> (n, 3)``.  Both keep their direction and
        refer to the undeformed area.
    gravity_mm_s2: acceleration ``(x, y, z)`` in mm/s2, for example ``(0, 0, -9806.65)``; needs ``density_kg_m3``.
    contacts: rigid shapes that the body cannot enter: ``{"shape": "plane", "point_mm", "normal", "friction"}`` (the body is on the side the
        normal points to), ``{"shape": "sphere", "point_mm", "radius_mm", "friction"}`` or ``{"shape": "cylinder", "point_mm", "axis",
        "radius_mm", "friction"}``; ``"move": [{"by_mm": (x, y, z), "ramp": (start, end)}, ...]`` moves the shape.  With friction the order of the
        loads matters: give loads, supports and movements a ``"ramp"`` ``(start, end)`` between 0 and 1 (default the whole way).
    gravity_ramp: the same for gravity, for example ``(0.5, 1)`` to squeeze first and let go of the table later.
    steps: number of load steps to start with; more are taken when Newton's method needs them.
    max_stress_jump: refuse the answer when the stress differs between neighbouring elements by more than this fraction (the mesh is too coarse).
    tol: relative force imbalance at which Newton's method stops.

Returns:
    ``nodes_mm (N,3)`` deformed corner nodes, ``surface`` ``(nodes, triangles)`` deformed, ``displacement_mm``, ``stress_mpa (N,3,3)``
    (Cauchy, averaged at the nodes), ``von_mises_mpa``, ``pressure_mpa`` (mean of the three normal stresses with a minus sign),
    ``reactions_n (n_supports,3)`` = force of every support on the body, and the numbers to trust it by:
    ``force_imbalance_n`` (supports + loads + weight, should be 0), ``torque_imbalance_nmm``, ``stress_jump`` (fraction),
    ``contacts`` (one table each: ``force_n`` on the body, ``normal_n``, ``along_n``, ``area_mm2`` with ``area_uncertainty_mm2``,
    ``max_pressure_mpa``, ``pressure_mpa`` / ``traction_mpa`` / ``sticks`` at ``nodes``, ``stick_share``, ``penetration_mm`` = deepest overlap
    anywhere on the outside, ``resolved`` and ``point_n``: where a shape touches between the nodes, on an edge or on a corner, single points
    hold it; ``point_n`` is their part of ``normal_n``.  It depends on the edge length and is mostly too large, so with ``resolved`` = False use
    shorter edges there before you trust the force, ``cone_excess`` = largest friction beyond friction x pressure, as a fraction of the largest pressure),
    ``history`` (after each load step: time, deformed nodes, and force and area of every contact), ``volume_ratio`` (min, mean, max), ``energy_nmm``, ``newton_iterations``, ``load_steps``, ``stable``, ``material``.
    Measured: 3 s for 650 nodes and 18 s for 1,900 nodes (10 % compression in one step, no contact).

How good the contact is (rubber half ball of 10 mm radius on a plate, against the closed formulas; ``a`` = contact radius): with edges of
a/5 the largest pressure is right within 1 % and the pressure curve within 5 %; with a/3 within 8 % and 14 %.  With friction (edges a/4) the radius
of the part that sticks is right within 1 to 10 %, the friction curve within 9 to 17 %, and the sideways movement is 22 to 28 % larger
than the formula (Cattaneo-Mindlin).  That formula is for an endless body; the difference shrinks with the size of the contact
(sideways stiffness 0.78, 0.86 and 0.91 of the formula at a/R = 0.10, 0.05 and 0.025 with edges of a/5).  The finite size is the cause: a second,
independent calculation of a half ball gives 0.769, 0.851, 0.910, 0.971 and 0.995 at a/R = 0.1, 0.05, 0.025, 0.00625 and 0.001.

A body much longer than thick (more than about 50 times) is slow and needs many load steps here.  For strings, cables and thin
rods a rod model is the right tool, not a solid mesh.

Raises:
    ValueError: the body is not held, a load is missing data, no convergence, a folded element, an unstable equilibrium, a mesh that is
        too coarse, or strains above 5 % with the ``linear`` material.

呼び出し例 / call example::

    import softbody, softmesh
    block = softmesh.soft_box_mesh((10, 10, 10), (2, 2, 2))
    rubber = softbody.soft_material("neo_hookean", young_mpa=1.0, poisson=0.5, source="example value")
    r = softbody.soft_equilibrium(block, rubber,
                                  supports=[{"where": {"high_mm": (None, None, 0)}, "move_mm": (0, 0, 0)},      # the bottom is glued
                                            {"where": {"low_mm": (None, None, 10)}, "move_mm": (0, 0, -1)}],    # the top is pressed by 1 mm
                                  max_stress_jump=1.0)
    assert r["reactions_n"][0, 2] > 10 and r["force_imbalance_n"] < 1e-6                                       # N

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [soft_ball_grip](../../../../examples_3d/soft_ball_grip.py) — `py -3.11 examples_3d/soft_ball_grip.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_grip](soft_grip.md) · [cable_shape](cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`soft_body`)

[soft_solid_mesh](soft_solid_mesh.md) · [soft_box_mesh](soft_box_mesh.md) · [soft_material](soft_material.md) · [soft_grip](soft_grip.md) · [cable_properties](cable_properties.md) · [cable_shape](cable_shape.md) · [cable_stiffness_from_shape](cable_stiffness_from_shape.md)

---
*Provenance: softbody.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
