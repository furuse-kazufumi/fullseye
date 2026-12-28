---
op: arm_ik
dim: drive
category: armkin
in: table × matrix
out: table
gpu: なし
examples: [arm_carries_bar, arm_picks_box]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# arm_ik — DRIVE `armkin` op

- **データ種**: `table × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_ik(arm: 'dict', tip_pose, *, singular_tol: 'float' = 1e-06) -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_ik(arm: 'dict', tip_pose, *, singular_tol: 'float' = 1e-06) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_ik")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Inverse kinematics in closed form: all joint angles (up to 8 sets) that bring the tool tip to a pose.

For arms with 6 turning joints where axis 2 is square to axis 1, axis 3 is parallel to axis 2, and either the axes
4, 5, 6 meet in one point (most industrial arms) or the axes 2, 3, 4 are parallel and 5 and 6 meet (UR type). Any
other arm is refused with the reason; use :func:`arm_ik_numeric` for it.

``tip_pose`` is ``(4, 4)`` or ``(N, 4, 4)``. Returned, with a leading axis ``N`` in the second case: ``q_rad``
(8 x 6; nan where a branch has no answer), ``ok`` (8), ``count``, ``reason`` (8 words: ``ok``, ``unreachable``,
``singular``, ``limit``, ``not_found`` if the check at the end failed), ``why`` (one word for the pose, ``ok`` if there is any answer),
``limit_joints`` (8 x 6: the joints that are outside their range) and ``kind``. The place in the 8 always means the
same branch (4 = shoulder, 2 = wrist, 1 = elbow), so neighbouring poses can be compared.

``why`` is one word and names the reason nearest to success, ``limit`` before ``singular``. ``reason_count`` gives the number
of branches for every word (4 singular and 4 outside the ranges, say). ``try_search`` is True if a branch is singular:
:func:`arm_ik_numeric` may then find an answer that is missing here, also where ``why`` is ``limit``.

A pose at a singular position has no answer here: there two branches fall together or a joint can take any value.
``singular_tol`` (sine of the angle, or length / arm length) says how near counts. Angles are given in
(-180, 180] degrees, moved by as few full turns as needed where only that lies in the range (a joint with the range 744 to
746 degrees gets 745); with a range wider than a full turn
(+-360 degrees of a UR5e) the same position is also reached with any joint 360 degrees further, as long as that lies in
the range; those answers are **not** listed. The angles here can therefore be a full turn away from where the arm stands:
use :func:`arm_ik_pen` with ``near_rad`` or ``armpath.arm_path`` with ``start_rad``, which take the turns into account.
Every answer is put through :func:`arm_fk` before it is returned.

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

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik_numeric](arm_ik_numeric.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
