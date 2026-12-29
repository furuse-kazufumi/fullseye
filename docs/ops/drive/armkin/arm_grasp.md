---
op: arm_grasp
dim: drive
category: armkin
in: table × any × any × signal
out: table
gpu: なし
examples: [arm_carries_bar, arm_to_moveit]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# arm_grasp — DRIVE `armkin` op

- **データ種**: `table × any × any × signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_grasp(arm: 'dict', things, name: 'str', q_rad, *, touch=(), slip_m: 'float' = 0.0, slip_deg: 'float' = 0.0, fit_m: 'float' = 0.008) -> 'dict'` (実装を直接呼ぶなら `import armcell; armcell.arm_grasp(arm: 'dict', things, name: 'str', q_rad, *, touch=(), slip_m: 'float' = 0.0, slip_deg: 'float' = 0.0, fit_m: 'float' = 0.008) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_grasp")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The moment of gripping: a thing in the cell stops being one and becomes a part of the arm, just where it is.

``things`` as for ``arm_clearance``, ``name`` the one that is gripped, ``q_rad`` (n) where the arm stands. The other arguments are those of
:func:`arm_attach`. Returned: ``arm`` (now holding it) and ``things`` (without it), for the motions that follow.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_carries_bar](../../../../examples/arm_carries_bar.py) — `py -3.11 examples/arm_carries_bar.py`
- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armcell.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
