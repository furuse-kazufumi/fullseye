---
op: arm_scene_write
dim: drive
category: armkin
in: table
out: table
gpu: なし
examples: [arm_to_moveit]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_scene_write — DRIVE `armkin` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_scene_write(arm: 'dict', things=None, q_rad=None, *, leave_out=(), frame: 'str' = 'world', tool_radius_m: 'float' = 0.005) -> 'dict'` (実装を直接呼ぶなら `import armmoveit; armmoveit.arm_scene_write(arm: 'dict', things=None, q_rad=None, *, leave_out=(), frame: 'str' = 'world', tool_radius_m: 'float' = 0.005) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_scene_write")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The things around the arm and what it holds, in the fields of MoveIt's ``PlanningScene`` message (a dict of plain numbers).

``json.dumps`` of ``msg`` is also YAML, for example for ``ros2 topic pub --once /planning_scene moveit_msgs/msg/PlanningScene``. ``things`` as in
``arm_clearance``; ``frame`` is the frame they are given in. ``q_rad`` is where the arm stands. ``leave_out``: pairs (part, thing) that may touch.
It belongs to the URDF of :func:`arm_urdf_write` (with the same ``tool_radius_m``), whose links it names; for an arm of ``arm_from_urdf`` to the original file, of which only the tip
link is known here.

A held part (``arm_attach``) becomes an attached object at the flange with ``touch_links``: what it was allowed to touch. The scene is a change
(``is_diff``) that adds; the allowed pairs in it are complete, since MoveIt puts them in place of its own.

Returned: ``type``, ``msg`` (the message) and ``notes`` with what the message does not say (room for slip, for example): the form of ``ros_message``, so
``ros_text`` sends it on. A path of joint angles is a message of its own: ``ros_message(..., "JointTrajectory")`` with the ``joint_names`` of
:func:`arm_urdf_write`.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armmoveit.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
