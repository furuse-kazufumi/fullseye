---
op: scalar_transport_2d
dim: drive
category: smoke_transport
in: image2d × any × scalar × scalar × scalar
out: table
gpu: なし
examples: [gas_leak_ventilation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# scalar_transport_2d — DRIVE `smoke_transport` op

- **データ種**: `image2d × any × scalar × scalar × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.scalar_transport_2d(concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None, boundary='closed', dt_s=None, n_frames=11)` (実装を直接呼ぶなら `import scalartransport; scalartransport.scalar_transport_2d(concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None, boundary='closed', dt_s=None, n_frames=11)`、台帳から引くなら `opsdrive.get("scalar_transport_2d")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Advect and diffuse a concentration on a 2-D grid for ``duration_s`` -> dict.

``concentration``: the start, shape (H, W), 0 or more, in any amount per m^2 (g/m^2, particles/m^2). ``velocity_m_s``: 2 numbers (a
uniform flow) or a field of shape (2,) + the grid, components in the order of the axes (row, col) (a positive row
velocity points down), steady over the run. ``diffusivity_m2_s``: 0 for pure advection. ``cell_size_m``: the edge of a cell, one number or one per axis.
``source``: amount per m^2 per second, the shape of the grid (a chimney, a leak: rate / cell area). ``boundary``:
``"closed"`` (walls: nothing passes, the total stays the same) or ``"open"`` (what flows out leaves, nothing flows
in, no diffusion through the border). ``dt_s``: None picks the longest stable step; a longer one is refused with
the reason. ``n_frames``: frames at equally spaced times from 0 to ``duration_s``.

Returns ``frames`` (n_frames, ...), ``times_s``, ``mass`` (total amount at each frame, concentration x cell
volume), ``mass_from_sources`` and ``mass_out_through_border`` (over the run; the total at the end equals the start
plus the first minus the second to rounding), ``dt_s``, ``n_steps``, ``courant`` and ``diffusion_number`` (of the
steps taken), ``peak_loss_estimate`` (about how much too low the peak is because the cells are coarse, 0 to 1) and
``divergence_per_s`` (the largest where the smoke is). Warns (RuntimeWarning) when the smoke is too thin for the
cells, when the flow drives it into a closed wall, when an open border holds back what would diffuse out, and when
the flow is not free of divergence. Raises ValueError for values that are not finite, shapes that do not match, a negative
concentration or diffusivity, a sink that takes more than there is, a run too large, a size not above 0, or a step beyond the limits.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gas_leak_ventilation](../../../../examples/gas_leak_ventilation.py) — `py -3.11 examples/gas_leak_ventilation.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`smoke_transport`)

[scalar_transport_3d](scalar_transport_3d.md) · [gaussian_puff](gaussian_puff.md)

---
*Provenance: scalartransport.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
