---
op: pour_from_tilt
dim: drive
category: liquid_vessel
in: signal × scalar × scalar × scalar × scalar × scalar
out: table
gpu: なし
examples: [air_density_and_vessels]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# pour_from_tilt — DRIVE `liquid_vessel` op

- **データ種**: `signal × scalar × scalar × scalar × scalar × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.pour_from_tilt(time_s, length_m, width_m, lip_height_m, initial_depth_m, omega_deg_s, start_deg=0.0, max_deg=None, discharge_coefficient=0.62, g_m_s2=9.80665, max_step_s=None)` (実装を直接呼ぶなら `import liquidvessel; liquidvessel.pour_from_tilt(time_s, length_m, width_m, lip_height_m, initial_depth_m, omega_deg_s, start_deg=0.0, max_deg=None, discharge_coefficient=0.62, g_m_s2=9.80665, max_step_s=None)`、台帳から引くなら `opsdrive.get("pour_from_tilt")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

四角い容器を傾けて縁から注ぐ時の、流れ出る量の時間変化(堰の式)。

Liquid poured over the front lip of a rectangular box tilted front down -> dict.

The box: floor ``length_m`` long (front to back) and ``width_m`` wide, front wall ``lip_height_m`` high, back wall
taken high enough. It holds liquid ``initial_depth_m`` deep when level and is tilted about the foot of the front
wall from ``start_deg`` at ``omega_deg_s`` (0 keeps the tilt) up to ``max_deg`` (kept from then on; at most 89 deg).
Flow over the lip is a sharp-crested weir with ``discharge_coefficient`` (about 0.62 for a thin lip).

Returns ``time_s``, ``tilt_deg``, ``head_m`` (surface above the lip, 0 or less when nothing flows),
``outflow_m3_s``, ``volume_m3`` (still held), ``poured_m3`` and ``first_pour_s`` (NaN if it never pours).
``max_step_s``: the Runge-Kutta step (default a 2000th of the last time). Raises ValueError for values not finite or
not above 0, a depth above the lip, a negative or unsorted time, or a tilt past 89 deg.

Example::

    import numpy as np
    import liquidvessel

    r = liquidvessel.pour_from_tilt(np.linspace(0.0, 14.0, 29), 0.3, 0.1, 0.1, 0.06, 5.0)   # 5 degrees per second
    assert r["poured_m3"][0] == 0.0 and np.allclose(r["poured_m3"] + r["volume_m3"], 0.3 * 0.1 * 0.06)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [air_density_and_vessels](../../../../examples/air_density_and_vessels.py) — `py -3.11 examples/air_density_and_vessels.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`liquid_vessel`)

[tank_drain](tank_drain.md) · [slosh_modes](slosh_modes.md) · [slosh_period_fit](slosh_period_fit.md)

---
*Provenance: liquidvessel.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
