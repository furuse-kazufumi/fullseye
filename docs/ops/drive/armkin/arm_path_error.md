---
op: arm_path_error
dim: drive
category: armkin
in: table × matrix × points
out: table
gpu: なし
examples: [arm_writes_text]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# arm_path_error — DRIVE `armkin` op

- **データ種**: `table × matrix × points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_path_error(arm: 'dict', q_rad, points_m, *, pen_down=None, paper_pose=None, between: 'int' = 8) -> 'dict'` (実装を直接呼ぶなら `import armpath; armpath.arm_path_error(arm: 'dict', q_rad, points_m, *, pen_down=None, paper_pose=None, between: 'int' = 8) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_path_error")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

How far the drawn line is from the wanted one, in mm: joint angles put back through the forward kinematics.

The tip is compared at the points and at ``between`` places inside every step, where each joint moves evenly from one
value to the next, as a controller that interpolates joints does; there the distance is to the straight piece between
the two points. ``pen_down`` (N) limits it to steps with the pen on the paper. With ``paper_pose`` the part square to
the sheet is given too: ``above_mm`` (the pen floats) and ``below_mm`` (it is pressed in), largest values.

Returned: ``at_points_max_mm``, ``at_points_mean_mm``, ``between_max_mm``, ``between_mean_mm``, ``worst_index`` (step)
and ``tip_m`` (N - 1, ``between`` + 1, 3: the drawn line, step by step). Bending, backlash and calibration of a real
arm are not in it.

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
