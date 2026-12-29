---
op: arm_free_path
dim: drive
category: armkin
in: table × signal × signal
out: table
gpu: なし
examples: [arm_carries_bar, arm_picks_box]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_free_path — DRIVE `armkin` op

- **データ種**: `table × signal × signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_free_path(arm: 'dict', start_rad, goal_rad, *, clearance_m: 'float' = 0.01, floor_z_m=None, things=None, leave_out=(), mounted=(), tool_radius_m: 'float' = 0.005, radius_m=None, step_deg: 'float' = 2.0, max_nodes: 'int' = 4000, max_rows: 'int' = 100000, max_s: 'float' = 300.0, seed: 'int' = 0) -> 'dict'` (実装を直接呼ぶなら `import armplan; armplan.arm_free_path(arm: 'dict', start_rad, goal_rad, *, clearance_m: 'float' = 0.01, floor_z_m=None, things=None, leave_out=(), mounted=(), tool_radius_m: 'float' = 0.005, radius_m=None, step_deg: 'float' = 2.0, max_nodes: 'int' = 4000, max_rows: 'int' = 100000, max_s: 'float' = 300.0, seed: 'int' = 0) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_free_path")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Joint values from where the arm stands to a goal, without touching the things around: looked for, and proved if found.

``goal_rad`` is ``(n,)`` or several goals ``(K, n)``, for example the answers for several places to grip; the cheapest one that is
reached is taken. If the straight motion is not free, random positions (``seed``; the same seed gives the same path) are
joined to a net, the shortest way through it is checked, and what is found is shortened. The other arguments are those of
``arm_clearance``.

``ok`` True: every gap is at least ``clearance_m`` during the whole motion, also between the rows (``proved_m``; see
:func:`arm_motion_clearance`); a start that is nearer than that is the one exception, see below. If an end has less than 0.04 mm to spare, this holds to 0.02 mm. ``q_rad`` (M x n) are the rows, at most ``step_deg`` apart, ``corners`` the rows where the
direction changes, ``goal`` the number of the goal reached; further ``gap_m``, ``at``, ``parts``, ``rows_checked``, ``nodes``, ``notes``, and ``complete``
/ ``left_out`` as for a motion: a pair that could not be compared does not make ``ok`` False.

Where the arm stands nearer to something than ``clearance_m``, but does not touch it, the first piece may only lead away from it: the
pairs that are too near never come nearer than at the start (to 0.1 mm) until they have ``clearance_m``, and have it from there on.
``start_gap_m`` is the gap at the start, ``clear_from`` (as ``at``) where the last of them is far enough; ``gap_m`` and ``proved_m`` speak of what follows.

``ok`` False: ``why`` is ``start`` (touches something, no straight way off it was found, or outside the joint ranges) or ``goal`` (nearer
than ``clearance_m`` or outside the ranges; ``parts`` and ``gap_m`` say what), or ``not_found``: **no proof that there is none**, try more ``max_nodes``
or another ``seed``; or ``max_rows`` / ``max_s``: the search was stopped before it was through. ``max_rows`` limits the positions that are asked, so
the same input still gives the same answer. ``max_s`` (seconds) is only a safety net: if it stops the search the answer depends on the
speed of the computer. The last look at a path that was found is not cut short, so the call can take a little longer. Goals are taken
as they are, without other full turns. There is no timing: joint speed and acceleration, and the stop at every corner, are
left to whoever moves the arm.

This search is a small check that needs only numpy and scipy, on Windows too. For planning at scale, for timing and for the control
of a real arm use the planners made for it (MoveIt, OMPL and others).

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_carries_bar](../../../../examples/arm_carries_bar.py) — `py -3.11 examples/arm_carries_bar.py`
- [arm_picks_box](../../../../examples/arm_picks_box.py) — `py -3.11 examples/arm_picks_box.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armplan.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
