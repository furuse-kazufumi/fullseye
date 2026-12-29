---
op: potential_energy
dim: drive
category: armkin
in: table × signal × signal × matrix
out: scalar
gpu: なし
examples: [arm_effort]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# potential_energy — DRIVE `armkin` op

- **データ種**: `table × signal × signal × matrix` → `scalar`
- **呼び出し**: `import fullseye as fs; fs.ledger.potential_energy(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665)` (実装を直接呼ぶなら `import jointeffort; jointeffort.potential_energy(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665)`、台帳から引くなら `opsdrive.get("potential_energy")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

世界座標の高さから重力位置エネルギー（J）を求める。Gravitational potential energy (J) from world z.

Uses the same armkin model, batch shapes and link-local centres as gravity_torque. Zero is world z = 0.
回転関節のみ。gravity_torque と同じリンク座標系の重心を使う。基準面は世界 z = 0。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_effort](../../../../examples/arm_effort.py) — `py -3.11 examples/arm_effort.py`

## 型が繋がる次の op(`scalar` を入力に取れる)

[spin_from_marker_sequence](../balltrack/spin_from_marker_sequence.md) · [carla_transform_matrix](../carla/carla_transform_matrix.md) · [carla_pose_to_world](../carla/carla_pose_to_world.md) · [carla_camera_pose](../carla/carla_camera_pose.md) · [carla_xy_yaw](../carla/carla_xy_yaw.md) · [carla_scene_load](../carla/carla_scene_load.md) · [town_chain](../town/town_chain.md) · [osm_parse](../japan/osm_parse.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: jointeffort.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
