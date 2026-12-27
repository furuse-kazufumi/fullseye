---
op: soft_material
dim: 3d
category: soft_body
in: 
out: table
gpu: なし
examples: [soft_ball_grip]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.8  # fullseye lib version this note was generated for
---

# soft_material — 3D `soft_body` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.soft_material(kind, *, source, young_mpa=None, poisson=None, c1_mpa=None, c2_mpa=None, density_kg_m3=None) -> 'dict'` (実装を直接呼ぶなら `import softbody; softbody.soft_material(kind, *, source, young_mpa=None, poisson=None, c1_mpa=None, c2_mpa=None, density_kg_m3=None) -> 'dict'`、台帳から引くなら `ops3d.get("soft_material")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

柔らかい材料の定数を、出典つきの表にする(線形・neo-Hookean・Mooney-Rivlin)。

The constants of a soft material, with where they come from.

Args:
    kind: ``"linear"`` (small strain only), ``"neo_hookean"`` or ``"mooney_rivlin"``.
    source: where the numbers come from (data sheet, paper, own test).  Required, returned with every result.
    young_mpa: Young's modulus in MPa (1 MPa = 1 N/mm2 = 1e6 Pa); for ``linear`` and ``neo_hookean``.
    poisson: Poisson's ratio, 0 to 0.5.  0.5 = the volume does not change.  Required: rubber is near 0.5, foam near 0.
    c1_mpa, c2_mpa: the two constants of ``mooney_rivlin`` (shear modulus = 2 (c1 + c2)).
    density_kg_m3: needed only when gravity acts.

Returns:
    A table with the inputs and ``shear_mpa``, ``lame_mpa`` (infinite at Poisson ratio 0.5).

Raises:
    ValueError: a missing or impossible constant, no source, or a modulus that looks as if it was given in Pa.

呼び出し例 / call example::

    import softbody
    rubber = softbody.soft_material("neo_hookean", young_mpa=1.0, poisson=0.5, density_kg_m3=1100, source="own tensile test")
    assert abs(rubber["shear_mpa"] - 1 / 3) < 1e-12

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [soft_ball_grip](../../../../examples_3d/soft_ball_grip.py) — `py -3.11 examples_3d/soft_ball_grip.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_shape](cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`soft_body`)

[soft_solid_mesh](soft_solid_mesh.md) · [soft_box_mesh](soft_box_mesh.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_properties](cable_properties.md) · [cable_shape](cable_shape.md) · [cable_stiffness_from_shape](cable_stiffness_from_shape.md)

---
*Provenance: softbody.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
