---
op: soft_grip
dim: 3d
category: soft_body
in: table × table
out: table
gpu: なし
examples: [soft_ball_grip]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# soft_grip — 3D `soft_body` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.soft_grip(mesh, material, *, squeeze_mm, friction, axis=(1.0, 0.0, 0.0), gravity_mm_s2=(0.0, 0.0, -9806.65), steps=4, max_stress_jump=0.35) -> 'dict'` (実装を直接呼ぶなら `import softgrip; softgrip.soft_grip(mesh, material, *, squeeze_mm, friction, axis=(1.0, 0.0, 0.0), gravity_mm_s2=(0.0, 0.0, -9806.65), steps=4, max_stress_jump=0.35) -> 'dict'`、台帳から引くなら `ops3d.get("soft_grip")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

柔らかい物を平行な 2 本の指でつまみ、つぶれ・握る力・落とさない最小の力を返す。

Squeeze a soft object between two parallel fingers, then let it hang from them.

Args:
    mesh: result of ``soft_solid_mesh``.  600 to 2,000 nodes are a good size; shorter edges where the fingers touch help most (``refine``).
    material: result of ``soft_material`` with ``density_kg_m3``; ``neo_hookean`` or ``mooney_rivlin``.
    squeeze_mm: how much closer the fingers come after they touch the object, both together.
    friction: friction coefficient between finger and object.
    axis: direction from one finger to the other; must be level (at a right angle to gravity).
    gravity_mm_s2: gravity, or gravity minus the acceleration of the hand.
    steps: load steps of the squeeze: the points of the force curve.
    max_stress_jump: as in ``soft_equilibrium``.

Returns:
    ``squeeze_curve``: table of ``squeeze_mm``, ``force_n`` (one finger), ``area_mm2`` (one finger), ``max_pressure_mpa``;
    ``grip_force_n`` at the full squeeze (both without the part at single points, ``point_n`` of ``soft_equilibrium``), ``weight_n``, ``min_force_n`` = weight / (2 friction), the least force of one finger that holds the
    object, ``min_squeeze_mm`` read from the curve (``None`` when the curve does not reach it), ``safety`` = grip force / least force,
    ``holds``, ``reason`` when it does not, ``sag_mm`` (how far the middle of the object sinks between the fingers), and ``state``: the full result
    of ``soft_equilibrium`` at the end (deformed shape, stress, overlap, friction beyond its limit, force imbalance).
    When the object does not hold, ``state`` is the squeezed shape without gravity; its ``stable`` can be false when only a few nodes touch.
    Measured: 54 s for 646 nodes on three CPU cores (a ball squeezed by a fifth) and 2 minutes for 1,200 nodes.
    In that example the ball overlaps a finger by up to 0.14 mm at a squeeze of 6 mm (2.3 %); ``state["contacts"]`` gives the number for every call.

Raises:
    ValueError: no density, no friction, an axis that is not level, or any refusal of ``soft_equilibrium`` during the squeeze.

呼び出し例 / call example::

    import softbody, softgrip, softmesh
    block = softmesh.soft_box_mesh((10, 10, 10), (2, 2, 2))
    foam = softbody.soft_material("neo_hookean", young_mpa=0.05, poisson=0.45, density_kg_m3=2000, source="example value")
    r = softgrip.soft_grip(block, foam, squeeze_mm=0.5, friction=0.5, steps=2)
    assert r["holds"] and abs(r["min_force_n"] - r["weight_n"] / (2 * 0.5)) < 1e-12

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [soft_ball_grip](../../../../examples_3d/soft_ball_grip.py) — `py -3.11 examples_3d/soft_ball_grip.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](soft_equilibrium.md) · [cable_shape](cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`soft_body`)

[soft_solid_mesh](soft_solid_mesh.md) · [soft_box_mesh](soft_box_mesh.md) · [soft_material](soft_material.md) · [soft_equilibrium](soft_equilibrium.md) · [cable_properties](cable_properties.md) · [cable_shape](cable_shape.md) · [cable_stiffness_from_shape](cable_stiffness_from_shape.md)

---
*Provenance: softgrip.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
