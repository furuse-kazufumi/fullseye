---
op: arm_from_urdf
dim: drive
category: armkin
in: any
out: table
gpu: なし
examples: [arm_to_moveit]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# arm_from_urdf — DRIVE `armkin` op

- **データ種**: `any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_from_urdf(xml, *, base_link: 'str | None' = None, tip_link: 'str | None' = None, base_pose=None) -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_from_urdf(xml, *, base_link: 'str | None' = None, tip_link: 'str | None' = None, base_pose=None) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_from_urdf")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Robot arm from a URDF: the joints in a row between two links (``revolute``, ``continuous``, ``prismatic``, ``fixed``).

A ``str`` is the XML text itself; pass ``pathlib.Path`` for a file. DOCTYPE and entities are refused, and nothing the
file refers to is opened: mesh and texture names are only listed under ``ignored``, and a file with ``xacro`` or
``include`` elements is refused (expand it first). Lengths are metres and angles radians, as URDF defines them.
Without ``base_link`` the root is used; without ``tip_link`` the tree must have a single end, otherwise the ends are
named in the error. Mimic, planar and floating joints on the way are refused. ``base_pose`` places the base link in
the world.

A ``velocity`` of 0, none, or no ``<limit>`` at all (allowed for ``continuous``) is taken as "not stated": the speed of that joint is then unlimited (None), a
``UserWarning`` names it and ``speed_unknown`` lists it. Set ``arm["speed"]`` before trusting the times of a path.

``unread`` names every element and attribute that was not used (shapes, masses, safety limits, links off the way ...), so that nothing is lost
without a word. ``suspect`` lists values that are hardly m or rad (more than 10 m between two joints, a turn beyond 2 pi in ``rpy``, a
range of more than two turns, a speed above 50 rad/s): most likely mm or degrees; a ``UserWarning`` says so, nothing is converted. Small
values in the wrong unit cannot be told from right ones: compare one known position of the tip.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md) · [arm_ik_numeric](arm_ik_numeric.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
