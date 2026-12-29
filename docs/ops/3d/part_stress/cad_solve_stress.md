---
op: cad_solve_stress
dim: 3d
category: part_stress
in: table
out: table
gpu: なし
examples: [cad_stress_photo]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cad_solve_stress — 3D `part_stress` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cad_solve_stress(shape, *, young_mpa, poisson, supports, loads=(), thickness_mm=None, mm_per_px=None, method='auto', edge_mm=None, refine=(), read_at_mm=None) -> 'dict'` (実装を直接呼ぶなら `import cadstress; cadstress.cad_solve_stress(shape, *, young_mpa, poisson, supports, loads=(), thickness_mm=None, mm_per_px=None, method='auto', edge_mm=None, refine=(), read_at_mm=None) -> 'dict'`、台帳から引くなら `ops3d.get("cad_solve_stress")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

部品の形・固定・荷重から応力と変位を計算し、網の粗さの目安・反力・外形の寸法を必ず添えて返す(「安全」の判定はしない)。

Calculate stress and displacement of an elastic part from its shape, supports and loads, with the numbers to judge the result by.

A flat part of one thickness (up to a quarter of its width) that is loaded in its plane is calculated as a plate (plane stress); every other shape
as a solid.  ``method`` and ``method_reason`` in the result say which.  A flat part whose loads or supports would bend it (a push out of its plane, a pull on
one face, a moment across the thickness) is calculated as a solid too; an outline or a picture, which has no solid, is refused then.  The part is
calculated twice, coarse and fine; the answer is the fine one, and ``change_percent`` says how far it moved.

Args:
    shape: result of :func:`cad_read_step`; or ``(vertices, triangles)`` in mm of a closed surface; or ``{"outline_mm": (N, 2) points, "holes_mm":
        [points, ...], "thickness_mm": t}``; or a true/false picture of the part with ``mm_per_px`` and ``thickness_mm`` (then x runs to the
        right and y **down**, and the centre of the first pixel is 0, 0; an outline from pixels is known to about half a pixel).
    young_mpa: Young's modulus, MPa (steel about 210000, aluminium about 70000).
    poisson: Poisson's ratio, 0 to below 0.5.
    supports: a list of ``{"where": place, "move_mm": (x, y, z)}``; ``None`` leaves a direction free.  ``place`` is a box ``{"low_mm": (x, y, z),
        "high_mm": (x, y, z)}`` (``None`` = no limit) or a function of the positions ``(n, 3)`` that returns true or false.  A support holds the nodes
        of the mesh in its place (one between the nodes the nearest node), so its ends can lie half an edge off.
    loads: a list of ``{"where": place}`` with one of ``"force_n": (x, y, z)`` (total, spread evenly), ``"traction_mpa": (x, y, z)`` or
        ``"pressure_mpa": p`` (pushes against the surface).  A plate is loaded at its rim and in its holes; when a
        closed surface was given, also on its flat faces, if both are pulled alike.  A stress acts on exactly the chosen part of the surface, also where that ends in the
        middle of an element.  Beside a chosen side, strips narrower than 0.1 % of the part are taken as the tolerance of the limit and carry nothing.  A box may be as
        narrow as it likes; a function is asked at places 1/133 of the thickness (a solid: 1/24 of an edge of the mesh) apart, and what is smaller can be missed.
    thickness_mm: thickness, for an outline or a picture.
    mm_per_px: size of a pixel, for a picture.
    method: ``"auto"``, ``"plane"`` or ``"solid"``.
    edge_mm: edge length of the coarse mesh; the fine one has 0.6 of it (a plate) or is finer around the largest stress (a solid).  Default from the size of the part.
    refine: places with shorter edges, ``[{"center_mm": (x, y, z), "radius_mm": r, "edge_mm": e}]``.
    read_at_mm: ``(k, 3)`` points where the stress is wanted; a point outside the part is moved to the nearest place of the mesh
        (``at_mm``, ``distance_mm`` from the point that was asked for).

Returns:
    ``method``, ``method_reason``; ``size_mm``, ``volume_mm3``, ``thickness_mm``; ``nodes_mm (n,3)``, ``elements``, ``displacement_mm (n,3)``, ``stress_mpa
    (n,3,3)``, ``von_mises_mpa (n)`` (means at the nodes), ``disagreement_mpa (n)`` (largest minus smallest von Mises stress among the elements that
    meet at the node: the sign of a coarse mesh); ``peak`` (``von_mises_mpa``, ``at_mm``, ``disagreement_percent``, ``change_percent``; at a
    sharp inner corner, an end of a support or a clamped place the value has no limit: it is ``None``, with ``undetermined`` = the reason and
    ``highest_away_mpa`` = the largest value more than ``away_mm`` from such places); ``read`` (one table for each point of ``read_at_mm``); ``largest_displacement_mm``;
    ``reactions_n`` (one row for each support), ``load_n``, ``force_imbalance_n``, ``torque_imbalance_nmm``; ``young_mpa``, ``poisson``; ``coarse``; ``warnings`` (also when the loads
    cover only a part of the thickness: a plate gives the mean through the thickness, the stress close to such a load is higher);
    ``not_checked`` (what this calculation cannot tell).

Measured against the exact stress with the default edge length: as a plate, hole 0.8 %, thick cylinder 0.1 %, NAFEMS LE1 0.6 %, bending beam
below 0.1 %, each in under a second.  As a solid, beam below 0.1 % (3 s); thin plate with a hole 5.8 % (60 s, with a warning), 2.5 % with ``refine``.

Raises:
    ValueError: a part that can still move as a whole, separate parts, an open surface, a load or movement out of the plane of a plate, a place
        that selects nothing, strains above 5 %, or a wall that the mesh cannot fill.

呼び出し例 / call example::

    import cadstress
    plate = {"outline_mm": [(0, 0), (100, 0), (100, 40), (0, 40)], "thickness_mm": 4}
    r = cadstress.cad_solve_stress(plate, young_mpa=70000, poisson=0.33,
                                   supports=[{"where": {"high_mm": (0, None, None)}, "move_mm": (0, None, None)},      # the left end slides
                                             {"where": {"high_mm": (0, 0, None)}, "move_mm": (None, 0, None)}],
                                   loads=[{"where": {"low_mm": (100, None, None)}, "force_n": (16000, 0, 0)}])
    assert abs(r["peak"]["von_mises_mpa"] - 100) < 0.01 and r["method"] == "plane_stress"

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cad_stress_photo](../../../../examples_3d/cad_stress_photo.py) — `py -3.11 examples_3d/cad_stress_photo.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_compare_photo](cad_compare_photo.md)

## 同カテゴリ(`part_stress`)

[cad_read_step](cad_read_step.md) · [cad_compare_photo](cad_compare_photo.md)

---
*Provenance: cadstress.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
