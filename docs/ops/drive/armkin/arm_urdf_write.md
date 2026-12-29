---
op: arm_urdf_write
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

# arm_urdf_write — DRIVE `armkin` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_urdf_write(arm: 'dict', *, states=None, tool_radius_m: 'float' = 0.005) -> 'dict'` (実装を直接呼ぶなら `import armmoveit; armmoveit.arm_urdf_write(arm: 'dict', *, states=None, tool_radius_m: 'float' = 0.005) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_urdf_write")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The arm as the text of a URDF, with an SRDF that names the group and the pairs of links not to be compared.

``urdf`` has the links ``world``, ``base_link``, ``link_1`` ..., ``flange`` and ``tip``; the frame of ``flange`` is that of the last
link (``link_poses[-1]`` of :func:`armkin.arm_fk`), that of ``tip`` is the tip with its tool. The thick rods of ``arm["body"]`` become
cylinders and balls that fill the same space, those of a gripper (``arm_with_rods``) a link of their own each. The tool, from where it starts to
its tip, and what holds it (``tool mount``) are shapes of ``tip``, as thick as ``tool_radius_m`` says (as in ``arm_clearance``). Read it again with
``arm_from_urdf(text, tip_link="tip")``: the same joint angles give the same tip.

``srdf`` has the group ``arm`` from the base to the tip and ``disable_collisions`` for neighbours and for what is fixed to each other.
MoveIt knows only whole links, so pairs of rods on neighbours that ``arm_clearance`` does compare are lost there. So are links that are no
neighbours but share a joint or overlap in every position, as a tool at a wrist; ``notes`` names those. ``states`` is a mapping
name -> joint values in rad (named positions such as "home").

Returned: ``urdf``, ``srdf``, ``links`` (part -> link), ``joint_names``, ``notes`` (what the files do not say) and ``renamed``. Joint names, and the base and
tip links of an arm that was read from a file, keep their names. What is added gets a free name of letters, digits and _; where that is not the
name it had, ``renamed`` has both. What the arm holds is no part of them; see :func:`arm_scene_write`. They describe where things are, not the
dynamics (no masses), and carry no safety function; a real arm needs the files of its maker and its own calibration.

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
