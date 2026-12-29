---
op: arm_path
dim: drive
category: armkin
in: table × points × vector
out: table
gpu: なし
examples: [arm_writes_text]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_path — DRIVE `armkin` op

- **データ種**: `table × points × vector` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_path(arm: 'dict', points_m, direction, *, rolls: 'int' = 24, tip_speed_m_s: 'float' = 0.05, speed_scale: 'float' = 1.0, max_jump_rad: 'float' = 0.5, near_singular: 'float' = 0.01, start_rad=None) -> 'dict'` (実装を直接呼ぶなら `import armpath; armpath.arm_path(arm: 'dict', points_m, direction, *, rolls: 'int' = 24, tip_speed_m_s: 'float' = 0.05, speed_scale: 'float' = 1.0, max_jump_rad: 'float' = 0.5, near_singular: 'float' = 0.01, start_rad=None) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_path")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Joint angles over time for a pen along a path: the branch of the inverse is chosen for the whole path at once.

``points_m`` (N x 3) are close points of the path, ``direction`` (3) the pen, out of its tip. For an arm with a closed
form (:func:`armkin.arm_ik`) all branches at ``rolls`` turns about the pen compete, and the sequence with the least
joint motion that stays away from singular positions wins (dynamic programming; joint motion is counted relative to
the speed limits). Answers that differ by a full turn compete too: the angles returned are continuous, never jump by
360 degrees and stay inside the ranges. Any other arm is followed from several starts by :func:`armkin.arm_ik_numeric`.

``ok`` is True only if every point is reached without a jump of a joint above ``max_jump_rad``; otherwise ``q_rad`` is
nan and ``problems`` names the points: a list of ``{"index", "why"}`` with ``unreachable``, ``limit``, ``singular``,
``not_found`` or ``jump`` (no answer there continues the ones before); where branches fail for different reasons,
``reasons`` lists them all. A path that passes nearer to a singular
position than ``near_singular`` (smallest singular value, see ``arm_manipulability``) is returned with those points
in ``problems`` as ``near_singular``; that happens only where no turn of the pen avoids it.

``time_s`` keeps the tip at ``tip_speed_m_s`` or slower and each joint within ``speed_scale`` of its speed limit, everywhere
on the way when each joint moves evenly from one point to the next (the tip then runs on a curve that is a little longer than the
straight piece);
``slowed`` marks the steps where a joint and not the tip sets the pace. Acceleration is **not** limited. Further:
``joint_speed`` (N - 1 x n), ``speed_ratio`` (n, largest share of the limit), ``roll_rad``, ``smallest`` (per point).

``start_rad`` is where the arm stands. The path then begins at the answer nearest to it from which the whole path can be
followed, full turns included: if the pen is already at the first point, exactly there (a joint at 200 degrees stays at
200). ``start_move_rad`` (n) is what is left to move before the first point, for example -2 pi where a joint has to be
turned back by one turn because the path would leave its range; look at it before anything moves. It is None without
``start_rad``. That first motion itself is not planned, timed or checked.

Where the shortest path would leave a range, full turns are counted, but only up to four to either side of 0 (or of the
end nearest to 0 of a range that does not contain it). For a joint whose range goes further (a cable drum of +-10 turns, or a range open on one side) ``turns_capped`` (n) is then True: the
answer is valid, yet one with less motion, or one at all where ``ok`` is False, may lie beyond. False = nothing was cut.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_writes_text](../../../../examples/arm_writes_text.py) — `py -3.11 examples/arm_writes_text.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armpath.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
