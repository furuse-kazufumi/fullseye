---
op: cable_properties
dim: 3d
category: soft_body
in: 
out: table
gpu: なし
examples: [cable_stiffness_camera]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# cable_properties — 3D `soft_body` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.cable_properties(*, source, diameter_mm, inner_diameter_mm=0.0, young_mpa=None, poisson=0.4, bend_nmm2=None, twist_nmm2=None, axial_n=None, mass_g_per_m, min_bend_radius_mm=None) -> 'dict'` (実装を直接呼ぶなら `import softrod; softrod.cable_properties(*, source, diameter_mm, inner_diameter_mm=0.0, young_mpa=None, poisson=0.4, bend_nmm2=None, twist_nmm2=None, axial_n=None, mass_g_per_m, min_bend_radius_mm=None) -> 'dict'`、台帳から引くなら `ops3d.get("cable_properties")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

電線・ホース・ひもの曲げ・ねじり・伸びの固さと重さを、太さと材料の値か測った値から表にまとめる。

The numbers of a cable, hose or rod, with where they come from.

Args:
    source: where the numbers come from (data sheet, own test).  Required.
    diameter_mm: outer diameter; ``inner_diameter_mm`` above 0 for a hose.
    young_mpa: Young's modulus of a solid rod or a hose of one material; bending, twist and axial stiffness follow from it.
    poisson: only for the twist and shear stiffness from ``young_mpa``.
    bend_nmm2: measured bending stiffness E I in N mm2.  Use it for stranded cables: their wires slide, and E times I of the
        full section is far too stiff.  ``twist_nmm2`` (default: the same as ``bend_nmm2``) and ``axial_n`` (default: that of a solid rod with
        this bending stiffness and diameter) go with it.
    mass_g_per_m: mass per length.  0 leaves the weight out.
    min_bend_radius_mm: the smallest radius that the maker allows; ``cable_shape`` then says whether it is kept.

呼び出し例 / call example::

    import softrod
    hose = softrod.cable_properties(source="example value", diameter_mm=4, inner_diameter_mm=2, young_mpa=350, mass_g_per_m=11, min_bend_radius_mm=30)
    assert abs(hose["bend_nmm2"] - 350 * 3.141592653589793 / 64 * (4**4 - 2**4)) < 1e-6

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cable_stiffness_camera](../../../../examples_3d/cable_stiffness_camera.py) — `py -3.11 examples_3d/cable_stiffness_camera.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_shape](cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`soft_body`)

[soft_solid_mesh](soft_solid_mesh.md) · [soft_box_mesh](soft_box_mesh.md) · [soft_material](soft_material.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_shape](cable_shape.md) · [cable_stiffness_from_shape](cable_stiffness_from_shape.md)

---
*Provenance: softrod.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
