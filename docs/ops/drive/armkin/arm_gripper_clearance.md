---
op: arm_gripper_clearance
dim: drive
category: armkin
in: table × signal × any
out: table
gpu: なし
examples: [arm_picks_box]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# arm_gripper_clearance — DRIVE `armkin` op

- **データ種**: `table × signal × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_gripper_clearance(arm: 'dict', q_rad, stages, *, floor_z_m=None, things=None, leave_out=(), tol_m: 'float' = 0.001) -> 'dict'` (実装を直接呼ぶなら `import armplan; armplan.arm_gripper_clearance(arm: 'dict', q_rad, stages, *, floor_z_m=None, things=None, leave_out=(), tol_m: 'float' = 0.001) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_gripper_clearance")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Smallest gap of a gripper that opens or closes while the arm stands still, with a value it cannot fall below on the way.

``q_rad`` (n) is where the arm stands. ``stages`` are the shapes of the gripper one after another, at least two, each a mapping of
rods as for :func:`armcell.arm_with_rods` (ends as seen from the tip) with the same names. Between two stages the ends of the rods go
straight; fingers that swing on an arc need so many stages that this does not matter. ``leave_out`` names the pairs that are to
touch, the fingers and the part they grip.

Returned as by :func:`arm_motion_clearance`: ``gap_m``, ``proved_m``, ``at`` (0.5 = half way from the first stage to the second),
``parts``, ``rows_checked`` and ``notes``. The rods are compared with the floor and the things, not with each other and not with the
arm; ask :func:`armpath.arm_clearance` of the arm with the first and the last shape for that.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_picks_box](../../../../examples/arm_picks_box.py) — `py -3.11 examples/arm_picks_box.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armplan.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
