---
op: separation_picture
dim: drive
category: robot_separation
in: table × any
out: rgb
gpu: なし
examples: [robot_cell_separation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# separation_picture — DRIVE `robot_separation` op

- **データ種**: `table × any` → `rgb`
- **呼び出し**: `import fullseye as fs; fs.ledger.separation_picture(result, robot, cameras=(), *, pixels=480)` (実装を直接呼ぶなら `import separation; separation.separation_picture(result, robot, cameras=(), *, pixels=480)`、台帳から引くなら `opsdrive.get("separation_picture")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Draw the answer of separation_check from above, as an RGB uint8 picture.
separation_check の答えを上から見た RGB の絵にする。

Grey is the robot, light orange the required distance S around it, blue squares the cameras. A red dot is the nearest
reading and a purple ring the largest unseen gap. The picture is flat, so heights are not shown, and it is no evidence that a place is free.
灰色がロボット、薄い橙が必要距離 S、青い四角がカメラ。赤い点は最も近い読み、紫の輪は最大の死角。
高さは描かない。色の無い場所が空いている証拠にはならない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_cell_separation](../../../../examples/robot_cell_separation.py) — `py -3.11 examples/robot_cell_separation.py`

## 型が繋がる次の op(`rgb` を入力に取れる)

[spin_from_marker_sequence](../balltrack/spin_from_marker_sequence.md) · [carla_depth_decode](../carla/carla_depth_decode.md) · [carla_transform_matrix](../carla/carla_transform_matrix.md) · [carla_pose_to_world](../carla/carla_pose_to_world.md) · [carla_camera_pose](../carla/carla_camera_pose.md) · [carla_xy_yaw](../carla/carla_xy_yaw.md) · [carla_scene_load](../carla/carla_scene_load.md) · [town_chain](../town/town_chain.md)

## 同カテゴリ(`robot_separation`)

[separation_check](separation_check.md) · [depth_noise](depth_noise.md) · [depth_image](depth_image.md)

---
*Provenance: separation.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
