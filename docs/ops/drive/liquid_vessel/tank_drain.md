---
op: tank_drain
dim: drive
category: liquid_vessel
in: signal × scalar × scalar × any
out: table
gpu: なし
examples: [air_density_and_vessels]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# tank_drain — DRIVE `liquid_vessel` op

- **データ種**: `signal × scalar × scalar × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.tank_drain(time_s, initial_height_m, orifice_area_m2, tank_area_m2, discharge_coefficient=0.61, g_m_s2=9.80665, n_steps=200)` (実装を直接呼ぶなら `import liquidvessel; liquidvessel.tank_drain(time_s, initial_height_m, orifice_area_m2, tank_area_m2, discharge_coefficient=0.61, g_m_s2=9.80665, n_steps=200)`、台帳から引くなら `opsdrive.get("tank_drain")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

底の穴から抜ける容器の、液面の高さと流れ出る量の時間変化(Torricelli の式)。

Level and outflow of a vessel draining through a hole in its bottom (Torricelli) -> dict.

``time_s``: the times to report (s, >= 0, any order). ``initial_height_m``: the level above the hole at t = 0.
``orifice_area_m2``: the hole. ``tank_area_m2``: the cross-section, a number (a prism), a table
``(heights_m, areas_m2)`` read linearly (exact between its rows), or a function of the height that takes
and returns arrays (a cone: ``lambda h: np.pi * (r0 + h * np.tan(alpha)) ** 2``).
``discharge_coefficient``: 0.61 is a sharp-edged hole. ``n_steps``: the intervals in ``sqrt(h)`` to start
from; more are added where a function bends or steps (its times are then good to about 1e-9).

Returns ``time_s``, ``height_m`` (0 after the vessel is empty), ``outflow_m3_s``, ``volume_out_m3`` (let out
since t = 0) and ``drain_time_s``. Raises ValueError for an empty ``time_s``, values that are not finite or not above 0, a hole larger
than the cross-section at the bottom, a negative time, or a table that does not cover the liquid.

Example::

    import liquidvessel

    r = liquidvessel.tank_drain([0.0, 10.0, 60.0], 0.3, 1e-4, 0.01)   # 30 cm of water, 1 cm2 hole, 100 cm2 tank
    assert abs(r["height_m"][0] - 0.3) < 1e-12 and r["height_m"][2] == 0.0 and 40.0 < r["drain_time_s"] < 41.0

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [air_density_and_vessels](../../../../examples/air_density_and_vessels.py) — `py -3.11 examples/air_density_and_vessels.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`liquid_vessel`)

[pour_from_tilt](pour_from_tilt.md) · [slosh_modes](slosh_modes.md) · [slosh_period_fit](slosh_period_fit.md)

---
*Provenance: liquidvessel.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
