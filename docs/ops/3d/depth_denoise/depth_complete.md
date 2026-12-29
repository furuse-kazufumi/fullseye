---
op: depth_complete
dim: 3d
category: depth_denoise
in: depth
out: table
gpu: なし
examples: [cup_label_and_depth_holes]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# depth_complete — 3D `depth_denoise` op

- **データ種**: `depth` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.depth_complete(depth, image=None, *, noise_mm, invalid=None, max_hole_px=16.0, step_mm=None, min_samples=8.0, guide_sigma=None, max_scale_px=None, align_px=1, depth_step_mm=None)` (実装を直接呼ぶなら `import depthcomplete; depthcomplete.depth_complete(depth, image=None, *, noise_mm, invalid=None, max_hole_px=16.0, step_mm=None, min_samples=8.0, guide_sigma=None, max_scale_px=None, align_px=1, depth_step_mm=None)`、台帳から引くなら `ops3d.get("depth_complete")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Fill holes in a depth image (mm) with an uncertainty per pixel; judge sizes and grasps on flag == 0 (measured) only.

For sizes and grasps, also reject or review measured pixels marked ``stray``. Exclude filled and unknown pixels
from direct measurements. 寸法計測や把持の判断では、実測画素のうち ``stray`` は除外または確認し、補間画素と不明画素は計測から外す。

``depth``: (H, W) in mm; NaN, inf and, if given, the value ``invalid`` (e.g. 0) are holes. ``image``: an
optional (H, W) or (H, W, C) image aligned with the depth to within ``align_px`` pixels (whole number), used where
it or the depth shows two surfaces. Where steps seen in both tell the displacement, it is measured and used (said in
``notes``); else a pixel for which one within ``align_px`` picks another surface is unknown. ``noise_mm``: the sensor's
noise (standard deviation, mm), the uncertainty of a measured pixel and the least scatter a fit may claim.
``max_hole_px``: a pixel farther than this from any measured pixel is unknown. ``step_mm``: a jump in depth
that counts as a step (default 10 times ``noise_mm``). ``min_samples``: the effective number of measured
pixels a fit needs. ``guide_sigma``: the scale of the likeness weight in image units (default a quarter of
the image's 5..95 % range). ``max_scale_px``: the largest Gaussian scale (default
``max_hole_px``). ``depth_step_mm``: the step in which the sensor writes depth, if known (default: looked for in
the readings).

Returns ``depth_mm`` (measured kept bit for bit, filled values, NaN where unknown), ``uncertainty_mm``,
``flag`` (0 measured, 1 filled, 2 unknown), ``reason`` (0 none, 1 large hole, 2 step, 3 too few around,
4 unlike its surroundings in the image), ``assumes_continuous`` (filled pixels in a gap:
right only if the surface goes on), ``stray`` (measured pixels left out of the fits), ``noise_seen_mm``,
``scale_px`` (the Gaussian scale used), ``counts``, ``notes`` and ``checked``.

## 背景知識ガイド(この op の手前にある物理・規約)

- [blender_interop](../guides/blender_interop.md) — Blender との併用 — 形を作って fullseye で測る(軸・単位・正解データの罠)
- [depth_sensors](../guides/depth_sensors.md) — 深度センサの知識 — 測距原理・実機の値・欠測の出方

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cup_label_and_depth_holes](../../../../examples_3d/cup_label_and_depth_holes.py) — `py -3.11 examples_3d/cup_label_and_depth_holes.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`depth_denoise`)

[bilateral_filter_depth](bilateral_filter_depth.md) · [joint_bilateral](joint_bilateral.md) · [fill_holes](fill_holes.md)

---
*Provenance: depthcomplete.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
