---
op: arm_from_dh
dim: drive
category: armkin
in: matrix
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# arm_from_dh — DRIVE `armkin` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_from_dh(rows, *, convention: 'str', length_unit: 'str', angle_unit: 'str', prismatic=None, limits=None, speed=None, base_pose=None, name: 'str' = 'arm') -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_from_dh(rows, *, convention: 'str', length_unit: 'str', angle_unit: 'str', prismatic=None, limits=None, speed=None, base_pose=None, name: 'str' = 'arm') -> 'dict'`、台帳から引くなら `opsdrive.get("arm_from_dh")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Robot arm from a table of Denavit-Hartenberg parameters, one row ``(theta_offset, d, a, alpha)`` per joint.

``convention`` has no default because the same numbers give another arm under the other one:

* ``"standard"`` (distal; Universal Robots, Corke): link = Rz(theta) Tz(d) Tx(a) Rx(alpha)
* ``"modified"`` (proximal; Craig, Franka): link = Rx(alpha) Tx(a) Rz(theta) Tz(d), with ``a`` and ``alpha`` of the
  link *before* the joint in the row of the joint (Craig's a(i-1), alpha(i-1))

``length_unit`` is ``"m"`` or ``"mm"``, ``angle_unit`` ``"rad"`` or ``"deg"``; both must be given and also apply to
``limits`` (rows lower, upper) and ``speed`` (per second). ``prismatic`` marks sliding joints, whose value is added
to ``d``. Without ``limits`` a joint is unlimited: its row in ``arm["limits"]`` (and its
``arm["speed"]`` without ``speed``) is then None, which is also how to say so for one joint. ``base_pose`` (4 x 4, metres) says where the
base stands in the world, for example on a tilted plate or under a ceiling; every pose is then in the world frame.
The result is in metres and radians.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md) · [arm_ik_numeric](arm_ik_numeric.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
