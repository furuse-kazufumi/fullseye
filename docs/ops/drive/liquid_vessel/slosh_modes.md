---
op: slosh_modes
dim: drive
category: liquid_vessel
in: scalar
out: table
gpu: なし
examples: [air_density_and_vessels]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# slosh_modes — DRIVE `liquid_vessel` op

- **データ種**: `scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.slosh_modes(depth_m, length_m=None, radius_m=None, n_modes=3, m=1, g_m_s2=9.80665)` (実装を直接呼ぶなら `import liquidvessel; liquidvessel.slosh_modes(depth_m, length_m=None, radius_m=None, n_modes=3, m=1, g_m_s2=9.80665)`、台帳から引くなら `opsdrive.get("slosh_modes")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

四角い槽か円筒の中の液の、揺れの固有周期(線形の理論)。

Natural sloshing periods of the liquid in a rectangular tank or an upright circular cylinder (linear) -> dict.

Give ``length_m`` (a rectangular tank, the length along the motion) or ``radius_m`` (a cylinder), not both, and the
still ``depth_m``. For a cylinder ``m`` is the number of waves round the wall (1: the sideways modes that a sideways
shake excites, 0: the axisymmetric ones). Returns ``period_s``, ``frequency_hz``, ``wavenumber_rad_m`` (n_modes
each, mode 1 first), ``shallow_water_period_s`` (the limit ``k sqrt(g h)``) and ``kind``. Raises ValueError for both
or neither size, values not above 0, or ``n_modes`` < 1.

Example::

    import liquidvessel

    r = liquidvessel.slosh_modes(0.1, length_m=0.5)
    assert abs(r["period_s"][0] - 1.075) < 0.01               # the first mode of a 50 cm tank with 10 cm of water

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [air_density_and_vessels](../../../../examples/air_density_and_vessels.py) — `py -3.11 examples/air_density_and_vessels.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`liquid_vessel`)

[tank_drain](tank_drain.md) · [pour_from_tilt](pour_from_tilt.md) · [slosh_period_fit](slosh_period_fit.md)

---
*Provenance: liquidvessel.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
