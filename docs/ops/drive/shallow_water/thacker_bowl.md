---
op: thacker_bowl
dim: drive
category: shallow_water
in: any × scalar × scalar × scalar × scalar × scalar
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# thacker_bowl — DRIVE `shallow_water` op

- **データ種**: `any × scalar × scalar × scalar × scalar × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.thacker_bowl(shape, cell_size_m, t_s, h0_m, a_m, eta_m, gravity_m_s2=9.81)` (実装を直接呼ぶなら `import shallowwater; shallowwater.thacker_bowl(shape, cell_size_m, t_s, h0_m, a_m, eta_m, gravity_m_s2=9.81)`、台帳から引くなら `opsdrive.get("thacker_bowl")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Thacker's planar surface in a paraboloid bowl (closed form with a moving shoreline) -> dict.

The bowl ``b = -h0 (1 - r^2 / a^2)`` is centred on the grid (``r`` from the centre of the grid, cell centres at
integer multiples of ``cell_size_m``). The water surface is a plane that swings round the bowl with
``omega = sqrt(2 g h0) / a``: ``surface = eta h0 / a^2 (2 x cos(omega t) + 2 y sin(omega t) - eta)``, ``x`` along
columns and ``y`` along rows from the centre; the depth is ``max(0, surface - b)`` and the velocity, where wet,
``(v_row, v_col) = eta omega (cos(omega t), -sin(omega t))``. Returns ``bed_m``, ``depth_m``, ``velocity_m_s``
(2, H, W), ``period_s`` and ``omega_rad_s``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`shallow_water`)

[shallow_water_2d](shallow_water_2d.md)

---
*Provenance: shallowwater.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
