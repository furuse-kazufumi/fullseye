---
op: shallow_water_2d
dim: drive
category: shallow_water
in: image2d × scalar × scalar
out: table
gpu: なし
examples: [tank_spill_bund]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# shallow_water_2d — DRIVE `shallow_water` op

- **データ種**: `image2d × scalar × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.shallow_water_2d(depth_m, cell_size_m, duration_s, bed_m=None, velocity_m_s=None, *, boundary='closed', order=2, gravity_m_s2=9.81, dt_s=None, n_frames=11, dry_m=1e-06, refinement=False)` (実装を直接呼ぶなら `import shallowwater; shallowwater.shallow_water_2d(depth_m, cell_size_m, duration_s, bed_m=None, velocity_m_s=None, *, boundary='closed', order=2, gravity_m_s2=9.81, dt_s=None, n_frames=11, dry_m=1e-06, refinement=False)`、台帳から引くなら `opsdrive.get("shallow_water_2d")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Run the shallow-water equations on a 2-D grid for ``duration_s`` -> dict.

``depth_m``: water depth per cell (H, W), 0 where dry. ``cell_size_m``: the edge of a cell, which must be square. ``bed_m``: bed
height per cell (default flat 0). ``velocity_m_s``: start velocity, 2 numbers or a field (2, H, W) in the order
(row, col), a positive row velocity points down; default at rest. ``boundary``: ``"closed"`` (walls) or
``"open"`` (the cells beyond the border repeat the edge cells: waves pass out, and a flow
towards the inside at the border brings water in). ``order``: 1 or 2. ``gravity_m_s2``: g.
``dt_s``: None picks each step inside the limit; a given step that goes beyond it stops the run with the reason.
``n_frames``: frames at equally spaced times from 0 to ``duration_s``. ``dry_m``: below this depth the velocity
is 0 and the momentum is dropped. ``refinement``: also run on the grid with cells of half the size (the same
start, each cell split into 4) and return the difference.

Returns ``depth_m`` (n_frames, H, W), ``velocity_m_s`` (n_frames, 2, H, W), ``surface_m`` (bed + depth, so the
bed itself where dry), ``times_s``, ``conserved`` (``volume_m3`` per frame; ``out_m3`` the net volume out through an open
border, of which ``in_m3`` came in; ``clipped_m3`` added when rounding set negative depths to 0; ``balance_m3`` = end - start + out -
clipped, which is rounding; the start is the depth given, whatever frames are asked for),
``n_steps``, ``courant_max``, ``units`` and, with ``refinement``, ``refinement`` (``l1_depth_m`` per frame between
this grid and the fine grid averaged back, and the fine grid's ``n_steps``). ``short_wave_error``, ``steep_share`` and ``open_border_echo`` (each 0 to 1) tell how far
the run is from what these equations describe, taken at the start and at the frames (the last one at every step).

Shallow water means waves much longer than the depth, a gentle bed and no friction, viscosity or surface tension.
Warns (RuntimeWarning) when real waves would be more than 5 % slower than here because they are short against the depth,
when more than a tenth of the moving water is on a bed steeper than 1 : 3, and when more than a tenth of a wave comes
back from an open border because it meets it at an angle. Raises ValueError for values that
are not finite, shapes that do not match, negative depths, sizes not above 0, a ``dry_m`` above a tenth of the
largest depth, a run too large, or a step beyond the limit.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [tank_spill_bund](../../../../examples/tank_spill_bund.py) — `py -3.11 examples/tank_spill_bund.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`shallow_water`)

[thacker_bowl](thacker_bowl.md)

---
*Provenance: shallowwater.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
