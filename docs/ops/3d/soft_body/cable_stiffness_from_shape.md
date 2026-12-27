---
op: cable_stiffness_from_shape
dim: 3d
category: soft_body
in: points
out: table
gpu: なし
examples: [cable_stiffness_camera]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.8  # fullseye lib version this note was generated for
---

# cable_stiffness_from_shape — 3D `soft_body` op

- **データ種**: `points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cable_stiffness_from_shape(points_mm, *, mass_g_per_m=None, bend_nmm2=None, gravity='down', free_end=False, end_load_n=0.0, noise_mm=None, scale_error=0.0, end_error_mm=None, checked_plain=False, max_error=0.25) -> 'dict'` (実装を直接呼ぶなら `import softrod; softrod.cable_stiffness_from_shape(points_mm, *, mass_g_per_m=None, bend_nmm2=None, gravity='down', free_end=False, end_load_n=0.0, noise_mm=None, scale_error=0.0, end_error_mm=None, checked_plain=False, max_error=0.25) -> 'dict'`、台帳から引くなら `ops3d.get("cable_stiffness_from_shape")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

カメラに写った電線の線の形から、曲げの固さか張力を測り返す(形だけで決まらない時は値を出さない)。

Bending stiffness or tension of a cable, measured back from the line a camera sees.

The piece of line must hang free: nothing touches it between its first and last point.  How it is held outside the seen piece does not matter.

What a shape can tell.  With t the angle of the line, s the length along it, w the weight per length, H and V the pull at the first point::

    B t'' = H sin t - (V + w s) cos t

Every term has one unknown in front, so B, H, V and w times any number give the same shape.  A shape alone therefore gives ratios only:

* ``B/w`` and ``H/w`` when weight bends the cable: with the mass known these are stiffness and tension; with B known they are mass and tension;
* ``H/B`` when weight does not matter (``gravity=None``): tension only with B known.  Between fixed ends the shape says nothing about B itself;
* a hanging chain (B t'' much smaller than the rest): ``tan t = (V + w s)/H``.  B is not in it: only an upper limit;
* a straight piece, or one hanging straight down: nothing at all;
* a circular arc without weight (t'' = 0): bent by end moments, no pull, nothing about B;
* a natural curve of constant radius drops out (t'' does not change), but not at a free end: with ``free_end`` the cable must be straight by itself.

Lengths enter with the third power: a scale wrong by 1 % makes B/w wrong by 3 %.

Args:
    points_mm: points in order along the middle line, (N, 2) with the second axis up, or (N, 3), in mm (not pixels).
    mass_g_per_m: mass per length, if known (weigh a metre).
    bend_nmm2: bending stiffness, if known.
    gravity: ``"down"`` = minus the last axis, a direction, or ``None`` when weight does not matter (short stiff piece).
    free_end: the last point is the free end of the cable; ``end_load_n`` is a weight hanging there.  Far more exact than a piece with unknown ends.
    noise_mm: known error of one point, waves included; without it, it is taken from the misfit.  A misfit above 3 times this is refused.  Needed when the
        errors of the points go together over many neighbours: such a wave looks like a hidden weight.
    scale_error: relative error of the mm scale (0.01 = 1 %), counted into the errors.
    end_error_mm: with ``free_end``: how exactly the last point is the true end of the cable; without it one step between the points is taken.
        A line cut short by 1 mm of 300 makes the stiffness 1.1 % too small, so do not trim the free end.
    checked_plain: needed for a value of the stiffness, otherwise only a range is given.  ``True`` says that you have checked that nothing hangs on the seen piece (but ``end_load_n`` at a free end) and, for a free end, that the
        cable is straight by itself.  Without it, weights at the quarter points and at the free end (each about 0.3 of the cable's weight) and a natural
        curve (about 0.3 / length) are unknowns too, and the range gets wider.  A 300 mm piece bent by itself with a radius of 3 m looks 23 % softer.
    max_error: a value whose relative error (half of the 95 % range, halved again) is larger is not given (``None``).

Returns:
    ``bend_nmm2``, ``tension_n`` (level part of the pull; along the cable it is larger where the cable is steep), ``mass_g_per_m``: ``None`` where the
    shape does not tell, each with ``..._error`` (1 sigma); ``bend_range_nmm2`` (95 % range, ``None`` = open upwards),
    ``bend_at_most_nmm2`` (its upper end), ``bend_over_weight_mm3``, ``tension_over_weight_mm``,
    ``tension_over_bend_per_mm2`` (ratios, ``None`` where not told), ``why`` (reasons for every ``None``), ``fit_rms_mm``, ``out_of_plane_mm``, ``line_mm (M,2)`` (fitted
    line in the plane of the cable), ``misfit_is_smooth`` (a plain cable leaves a wave, not
    noise: a hidden weight, a natural curve or a wave in the points; then no value is given).  Errors of the points that go together over a few neighbours are
    allowed for: they make the range wider.

Raises:
    ValueError: too few points, a straight line, a line that is not in one vertical plane, or a line no free cable makes.

Checked on computed lines with noise (see the changelog), on pictures made from them, and on none of a real cable.

呼び出し例 / call example::

    import softrod
    wire = softrod.cable_properties(source="example value", diameter_mm=2, bend_nmm2=5000, mass_g_per_m=10)
    seen = softrod.cable_shape(wire, 300, [{"at_mm": 0, "point_mm": (0, 0, 0), "direction": (1, 0, 0)}], elements=20, other_starts=0)["points_mm"]
    r = softrod.cable_stiffness_from_shape(seen, mass_g_per_m=10, free_end=True, checked_plain=True)
    assert abs(r["bend_nmm2"] / 5000 - 1) < 0.01

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cable_stiffness_camera](../../../../examples_3d/cable_stiffness_camera.py) — `py -3.11 examples_3d/cable_stiffness_camera.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_shape](cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`soft_body`)

[soft_solid_mesh](soft_solid_mesh.md) · [soft_box_mesh](soft_box_mesh.md) · [soft_material](soft_material.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_properties](cable_properties.md) · [cable_shape](cable_shape.md)

---
*Provenance: softrod.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
