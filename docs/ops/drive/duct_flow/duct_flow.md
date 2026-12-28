---
op: duct_flow
dim: drive
category: duct_flow
in: mask × scalar
out: table
gpu: なし
examples: [duct_flow_wear]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# duct_flow — DRIVE `duct_flow` op

- **データ種**: `mask × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.duct_flow(section=None, pixel_size_m=None, *, viscosity_pa_s, pressure_gradient_pa_m=None, flow_rate_m3_s=None, outline=None, density_kg_m3=None) -> 'dict'` (実装を直接呼ぶなら `import ductflow; ductflow.duct_flow(section=None, pixel_size_m=None, *, viscosity_pa_s, pressure_gradient_pa_m=None, flow_rate_m3_s=None, outline=None, density_kg_m3=None) -> 'dict'`、台帳から引くなら `opsdrive.get("duct_flow")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

断面の写真か輪郭から、管や溝をゆっくり流れる液体・気体の流量と圧力の落ちを求める(層流)。

Slow flow along a straight duct or groove of any cross-section: the flow rate for a pressure drop, or the other way round -> dict.

``section`` (H, W): the cross-section as a picture, True (1, 255) = fluid. ``outline``: instead of it, or with it for the size of the
picture, the walls as closed curves of (row, col) points in pixels, bodies in the flow included, or what ``threshold_sub_pix`` returns; more exact.
Pass complete outlines. A plain point array can imply a closing edge even when part of the wall is missing.
壁が一周見えている輪郭を渡す。点の配列では、壁の一部が欠けていても両端を結ぶ辺が補われることがある。
``pixel_size_m``: the size of a pixel in metres (0.02 mm = 2e-5). ``viscosity_pa_s``: the dynamic viscosity (water 1.0e-3, air 1.8e-5,
oil 0.01 to 1). Give either ``pressure_gradient_pa_m`` (pressure drop per metre of duct, 1 bar over 2 m = 5e4) or ``flow_rate_m3_s``
(1 l/min = 1.667e-5); the other one comes out. ``density_kg_m3``: water 1000, air 1.2, oil 900; needed for the Reynolds number.

Returns ``flow_rate_m3_s``, ``pressure_gradient_pa_m``, ``axial_velocity_m_s`` (H, W) (the velocity along the duct, out of the picture; NaN in the
wall), ``mean_velocity_m_s``, ``max_velocity_m_s`` (with an outline from the finer grid of a
narrow channel, so it may be above the largest value of the picture), ``area_m2``, ``wetted_perimeter_m``, ``hydraulic_diameter_m``,
``poiseuille_number`` (friction factor times Reynolds number, 64 for a round pipe), ``wall_shear_mean_pa``,
``hydraulic_resistance_pa_s_m4`` (per metre of duct: ducts in a row add), ``n_regions`` and ``region_flow_m3_s`` (separate channels under
the same pressure drop, numbered as ``regions`` (H, W); one narrower than a pixel has a flow but may have no pixel there). With an outline
also ``wall_shear_max_pa`` and ``wall_shear_pa`` (H, W) at the pixels beside the wall (at a sharp corner that points into the flow the shear
has no limit and grows with finer pixels); a picture's steps would put those off by half, so they are None.
``wall_half_pixel_sensitivity``: the part by which the flow changes when all walls move by half a pixel: about the most a picture can
hide; for an outline that is right to 0.1 pixel take a fifth of it.

``laminar``: True, False, or None when ``density_kg_m3`` was not given; then ``density_limit_kg_m3`` is the density above which the first of
the channels passes a Reynolds number of 2000. With the density, ``reynolds_number`` (the largest of the channels, each with its own mean
velocity and width; all of them in ``region_reynolds_number``) and ``entrance_length_m`` (the first part of the duct, where the pressure
drop is larger). A flow that would not be laminar gives a RuntimeWarning: its real pressure drop is higher. ``notes`` says what else to mind.

From a mask the wetted perimeter, and what is made with it (hydraulic diameter, ``wall_shear_mean_pa``, Reynolds number), is right to about 5 %,
and ``poiseuille_number``, which has its square, to 8 % (the worst is an upright square, whose corners it cuts). ``wall_shear_max_pa`` from the contour
of a grey picture follows its small waves and may be tens of percent too high.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [duct_flow_wear](../../../../examples/duct_flow_wear.py) — `py -3.11 examples/duct_flow_wear.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`duct_flow`)

—

---
*Provenance: ductflow.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
