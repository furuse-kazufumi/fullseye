---
op: arm_attach
dim: drive
category: armkin
in: table × any × any × matrix
out: table
gpu: なし
examples: [arm_to_moveit]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_attach — DRIVE `armkin` op

- **データ種**: `table × any × any × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_attach(arm: 'dict', name: 'str', shape, pose, *, touch=(), slip_m: 'float' = 0.0, slip_deg: 'float' = 0.0, fit_m: 'float' = 0.008) -> 'dict'` (実装を直接呼ぶなら `import armcell; armcell.arm_attach(arm: 'dict', name: 'str', shape, pose, *, touch=(), slip_m: 'float' = 0.0, slip_deg: 'float' = 0.0, fit_m: 'float' = 0.008) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_attach")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The arm holding a part: a box, a cloud of points or a surface that moves with the tip and is compared like the arm itself.

``shape`` is ``{"box": (a, b, c)}``, ``{"points": P, "radius_m": r}`` or ``{"vertices": V, "faces": F}`` in the frame of the part, ``pose`` (4 x 4)
this frame as seen from the **tip**. ``touch`` names the parts of the arm that may touch it: the fingers (the ``tool mount`` of an offset tool is a name of its own). It is compared with
everything else, the line of the ``tool`` too, the things in the cell, the floor and the arm; ``leave_out`` and ``leaving`` accept its ``name``.

Inside, the part becomes thick rods that **enclose** it: never smaller, and at most ``oversize_m`` larger on any side. ``fit_m`` is
what is aimed at; a small value gives more rods, which takes longer. The inside of an open surface or behind a cloud stays unknown.

``slip_m`` and ``slip_deg`` say how far the part may sit off its place in the hand: any shift up to ``slip_m`` and any turn up to
``slip_deg`` about the tip. The rods grow by as much as each place of the part can move, so the ends of a long part grow most.

A tool that is put on later (``arm_with_tool``) does not move the part: it stays where it is on the last link, and ``pose`` follows the new tip.

Returned is a new arm; ``arm["attached"][name]`` has ``shape``, ``pose``, ``link``, ``link_pose`` (the part as seen from that link), ``touch``, ``rods``, ``oversize_m`` (without the slip) and
``slip_extra_m`` (the largest growth). The **weight** is not looked at: payload and the forces in the joints have to be checked elsewhere.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armcell.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
