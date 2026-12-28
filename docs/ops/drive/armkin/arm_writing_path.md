---
op: arm_writing_path
dim: drive
category: armkin
in: any × matrix
out: table
gpu: なし
examples: [arm_writes_text]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# arm_writing_path — DRIVE `armkin` op

- **データ種**: `any × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_writing_path(strokes, paper_pose, *, lift_m: 'float' = 0.01, step_m: 'float' = 0.001, travel_step_m: 'float' = 0.005) -> 'dict'` (実装を直接呼ぶなら `import armpath; armpath.arm_writing_path(strokes, paper_pose, *, lift_m: 'float' = 0.01, step_m: 'float' = 0.001, travel_step_m: 'float' = 0.005) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_writing_path")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Path of a pen tip in space for strokes on a sheet of paper, with the pen lifted between the strokes.

``strokes`` are polylines (K, 2) in metres on the sheet, for example of ``text_strokes``. ``paper_pose`` (4 x 4) is
the sheet in the base frame of the arm: x along the line of text, y up the sheet, z out of it towards the pen; it may
be tilted. Points are at most ``step_m`` apart on the paper and ``travel_step_m`` in the air, ``lift_m`` above it.

Returned: ``points_m`` (N x 3), ``direction`` (3, the pen, into the paper), ``pen_down`` (N), ``stroke`` (N, -1 in
the air) and ``paper_pose``. A point where the pen touches down or lifts counts as down.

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
