---
op: arm_scene_read
dim: drive
category: armkin
in: table
out: table
gpu: なし
examples: [arm_to_moveit]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_scene_read — DRIVE `armkin` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_scene_read(scene, *, frame: 'str' = 'world') -> 'dict'` (実装を直接呼ぶなら `import armmoveit; armmoveit.arm_scene_read(scene, *, frame: 'str' = 'world') -> 'dict'`、台帳から引くなら `opsdrive.get("arm_scene_read")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

What a ``PlanningScene`` message says (a dict, for example from ``json.load``), as ``things`` for ``arm_clearance`` and held parts.

``scene`` is the message itself or, as from :func:`arm_scene_write` and ``ros_from_text``, a dict with ``type`` and ``msg``.

Returned: ``things``; ``attached`` (name -> ``shape``, ``pose`` as seen from the link, ``link``, ``touch`` = names of links); ``q_rad`` with ``joint_names``
(None if not given); ``allowed``, the pairs that may touch; ``unread``, everything that is filled in but not understood, by name; ``notes``. An
object of several shapes gives several things, ``name/1``, ``name/2`` ... A held part goes to the arm with
``arm_attach(arm, name, x["shape"], inv(arm["tool"]) @ x["pose"])`` if ``x["link"]`` is the last link.

Objects in another frame than ``frame`` are named in ``unread``, not placed by guess: something that is there would then be missing, so look at
``unread`` before a gap is believed. Cylinders become prisms round them; cones and octomaps are not read. Values that look like mm or degrees are
named in ``notes``.

Refused, since any reading would be a guess: text or a number other than 0 and 1 where true or false belongs, text where a number belongs, names
that are there twice, a pose with other fields than position (x, y, z) and orientation (x, y, z, w). What is missing of a pose, or the frame,
has the value of a new message (0, w 1, ``frame``); ``notes`` says so.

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
*Provenance: armmoveit.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
