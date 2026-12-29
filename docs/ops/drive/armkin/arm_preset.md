---
op: arm_preset
dim: drive
category: armkin
in: 
out: table
gpu: なし
examples: [arm_carries_bar, arm_effort, arm_picks_box, arm_to_moveit, arm_writes_text]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_preset — DRIVE `armkin` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_preset(model: 'str' = 'ur5e', *, elbow_deg: 'float' = 160.0, base_pose=None) -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_preset(model: 'str' = 'ur5e', *, elbow_deg: 'float' = 160.0, base_pose=None) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_preset")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Robot arm of a real type from the published figures of its maker: ``"ur5e"`` (Universal Robots, 6 joints).

DH parameters: the nominal values in the maker's article "DH Parameters for calculations of kinematics and
dynamics" (universal-robots.com). 180 degrees/s for every joint. The range is +-360 degrees, except for the elbow,
where the maker's manuals differ: +-160 degrees in the one for SW 10.12.1, +-360 degrees in the one for SW 5.21 (page
"Technical Specifications UR5e" of each). The narrower one is used; ``elbow_deg=360`` gives the older figure (values up to
2 pi are refused, since they are probably radians). Which one
holds for your arm is written in the manual that came with it. ``base_pose`` places the base in the world.

``body`` holds 17 thick rods with round ends for :func:`armpath.arm_clearance`. They enclose the surfaces that the maker
publishes for this arm (Universal_Robots_ROS2_Description, ``meshes/ur5e/visual``), so they are never thinner than those but up to
some centimetres thicker at their ends; cables, screws that stick out and what is mounted are not in them. A delivered arm has its own calibrated values, which differ from the nominal ones; read them from the
controller when tenths of a millimetre matter.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_carries_bar](../../../../examples/arm_carries_bar.py) — `py -3.11 examples/arm_carries_bar.py`
- [arm_effort](../../../../examples/arm_effort.py) — `py -3.11 examples/arm_effort.py`
- [arm_picks_box](../../../../examples/arm_picks_box.py) — `py -3.11 examples/arm_picks_box.py`
- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`
- [arm_writes_text](../../../../examples/arm_writes_text.py) — `py -3.11 examples/arm_writes_text.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md) · [arm_ik_numeric](arm_ik_numeric.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
