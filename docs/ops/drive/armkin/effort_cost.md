---
op: effort_cost
dim: drive
category: armkin
in: table × signal × signal × matrix
out: table
gpu: なし
examples: [arm_effort]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# effort_cost — DRIVE `armkin` op

- **データ種**: `table × signal × signal × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.effort_cost(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665, torque_scale_Nm=None, motion_weight=0.01, q_start_rad=None)` (実装を直接呼ぶなら `import jointeffort; jointeffort.effort_cost(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665, torque_scale_Nm=None, motion_weight=0.01, q_start_rad=None)`、台帳から引くなら `opsdrive.get("effort_cost")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

重力トルクと現在角からの移動の費用。Cost of gravity torque and travel from the present joint angles.

Uses the inputs and batch shapes of gravity_torque. The two cost parts are sum((torque_Nm / scale)**2)
and motion_weight * sum((q_rad - q_start_rad)**2). Joint travel is unwrapped. The default scale is g times
the unloaded mass and bare-arm reach (1 N m for a zero scale). The default start is zero.
荷重によらない尺度で規格化する。移動量は角度差を一回転で折り返さない。既定の始点は零角度。
Returns cost, gravity_part, motion_part, motion_rad (joint-space norm), torque_Nm and torque_scale_Nm.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_effort](../../../../examples/arm_effort.py) — `py -3.11 examples/arm_effort.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: jointeffort.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
