---
op: arm_manipulability
dim: drive
category: armkin
in: table × signal
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# arm_manipulability — DRIVE `armkin` op

- **データ種**: `table × signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_manipulability(arm: 'dict', q_rad) -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_manipulability(arm: 'dict', q_rad) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_manipulability")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

How close a robot arm is to a singular position, where some direction of motion is lost.

From the singular values of the Jacobian, with its three rows of speed divided by ``length_m`` (the stretched length
of the arm) so that metres and radians can be compared: ``smallest`` (0 = singular), ``condition`` (largest /
smallest, inf when singular), ``manipulability`` (their product, Yoshikawa's measure) and ``lost_motion`` (6: the
direction, speed then turning, that is hardest to move in).

Only the directions the arm has at all are measured: 6 for most, 3 for an arm that stays in a plane, never more than
joints. Their number is found from a few other positions of the same arm, so a singular position does not hide it.
``motions`` (r x 6, unit rows: speed in units of ``length_m``, then turning) says which directions were measured here.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_ik](arm_ik.md) · [arm_ik_numeric](arm_ik_numeric.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
