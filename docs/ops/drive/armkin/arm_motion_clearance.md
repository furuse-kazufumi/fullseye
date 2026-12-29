---
op: arm_motion_clearance
dim: drive
category: armkin
in: table × matrix
out: table
gpu: なし
examples: [arm_carries_bar, arm_picks_box]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# arm_motion_clearance — DRIVE `armkin` op

- **データ種**: `table × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_motion_clearance(arm: 'dict', q_rad, *, floor_z_m=None, things=None, leave_out=(), mounted=(), tool_radius_m: 'float' = 0.005, radius_m=None, tol_m: 'float' = 0.001, leaving=(), leave_gap_m: 'float' = 0.003) -> 'dict'` (実装を直接呼ぶなら `import armplan; armplan.arm_motion_clearance(arm: 'dict', q_rad, *, floor_z_m=None, things=None, leave_out=(), mounted=(), tool_radius_m: 'float' = 0.005, radius_m=None, tol_m: 'float' = 0.001, leaving=(), leave_gap_m: 'float' = 0.003) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_motion_clearance")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Smallest gap of an arm along a whole motion, with a value it cannot fall below anywhere, also between the rows.

``q_rad`` (M x n) are joint values passed one after another, each joint going straight from row to row (as those of
``arm_path`` or :func:`arm_free_path`). ``arm_clearance`` looks at the rows only; here every piece is halved until what the
parts can move inside it no longer matters. The other arguments are those of ``arm_clearance``.

Returned: ``gap_m``, the smallest gap at a place that was asked (negative = goes through), and ``proved_m``, at most
``tol_m`` smaller: what the parts can still move between two places is taken off, so no place of the motion has a smaller gap
than that. ``at`` (2.25 = a quarter of the way from row 2 to row 3) and ``parts`` say where, ``step_deg`` is the largest
turn of a joint between two neighbouring places asked, ``rows_checked`` their number, ``notes`` what was not looked at.
``complete`` is False when something could not be judged (see also ``leaving``), or a pair of parts not compared, as a rod next to a sliding joint was too short there;
``left_out`` lists these pairs with the places ``from`` and ``to`` (as ``at``) between which that was so.

``leaving`` names pairs (part, thing) that touch at the start and come apart, such as a box that is lifted off another, or a pen and the
paper. Such a pair is not compared until its gap has reached ``leave_gap_m`` for the first time, and like any other from there on. Until
then it may not go further in than it was at the start. ``leaving`` in the answer has for each pair

* ``start_gap_m``, ``left_at`` (None = never came apart; ``complete`` is then False), the least ``gap_m`` and ``proved_m`` after it left;
* ``pressed_m``: 0 = it never went more than ``tol_m`` closer than at the start; else how much, at the place ``pressed_at``. ``gap_m`` and ``proved_m``
  of the whole motion then count it: a pair that was free at the start with the gap that was left, one that touched with minus ``pressed_m``;
* ``pressed_capped``: ``pressed_m`` is only the least it can be, as the middle line of the rod went into the thing or through it. With
  ``pressed_m`` 0 it was deep inside from the start: whether it was pushed in cannot be told, and ``complete`` is False;
* ``slid_m``: how far it moved before it began to come apart, while it overlapped as at the start. If that is further than a rod goes that
  is lifted straight off, it is not judged (what does it pass through beside its middle line?): a note says so, and ``complete`` is False.

For setting something down, give the motion backwards (``q_rad[::-1]``).

This holds for the rods and the things given, for joints that keep to the straight motion, and in the calculation of a
computer; a real controller may cut corners. The weight of what the arm holds is not looked at. Not for any decision about the safety of people.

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
