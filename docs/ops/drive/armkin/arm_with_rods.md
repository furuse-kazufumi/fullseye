---
op: arm_with_rods
dim: drive
category: armkin
in: table × any
out: table
gpu: なし
examples: [arm_carries_bar, arm_picks_box, arm_to_moveit]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# arm_with_rods — DRIVE `armkin` op

- **データ種**: `table × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_with_rods(arm: 'dict', rods) -> 'dict'` (実装を直接呼ぶなら `import armcell; armcell.arm_with_rods(arm: 'dict', rods) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_with_rods")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The arm with a gripper or a carried part, as thick rods that move with the tip; for the gaps, not for the kinematics.

``rods`` is a mapping name -> ``(start, end, radius_m)`` with both ends as seen from the **tip** (z out of the tool, m), for
example ``{"left finger": ((0.04, 0, -0.08), (0.04, 0, 0), 0.01)}``. A ball is a rod with equal ends. The arm needs a
``body``. A box is covered by several rods; they have to enclose it, as only they are looked at. Rods that move together are
listed under ``fixed`` in ``arm_clearance``, not compared. Returned is a new arm. Put the tool on first (``arm_with_tool``): the rods stay
where they are when the tip is moved later.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_carries_bar](../../../../examples/arm_carries_bar.py) — `py -3.11 examples/arm_carries_bar.py`
- [arm_picks_box](../../../../examples/arm_picks_box.py) — `py -3.11 examples/arm_picks_box.py`
- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armcell.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
