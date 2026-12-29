---
op: arm_clearance
dim: drive
category: armkin
in: table × matrix
out: table
gpu: なし
examples: [arm_carries_bar, arm_effort, arm_to_moveit, arm_writes_text]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_clearance — DRIVE `armkin` op

- **データ種**: `table × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_clearance(arm: 'dict', q_rad, *, floor_z_m=None, sheet_pose=None, sheet_size_m=None, tool_radius_m: 'float' = 0.005, radius_m=None, mounted=None, things=None, leave_out=()) -> 'dict'` (実装を直接呼ぶなら `import armpath; armpath.arm_clearance(arm: 'dict', q_rad, *, floor_z_m=None, sheet_pose=None, sheet_size_m=None, tool_radius_m: 'float' = 0.005, radius_m=None, mounted=None, things=None, leave_out=()) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_clearance")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Smallest gap between a robot arm, taken as thick rods, and a sheet, the floor and itself; negative = goes through.

The rods are ``arm["body"]`` (``arm_preset``: they enclose the published surfaces of the arm) or, with ``radius_m``, the lines
between the joints with that radius. ``floor_z_m`` is a level plane that the base stands on. ``sheet_pose`` (4 x 4, z
out of the sheet, as in :func:`arm_writing_path`) and ``sheet_size_m`` ((x0, x1), (y0, y1)) give a flat rectangle; the
tool is left out there, since its tip has to touch it (a part of the body that is only called ``tool`` is not). The tool is a rod from where it starts to the tip. Where
:func:`armkin.arm_with_tool` was given an ``offset_m``, a second rod ``tool mount`` of the same radius goes straight from the flange
(the origin of the last link) to that start, and is compared with everything, the sheet too: something has to hold the tool there.
If yours is held by a thicker or bent part, the gap of that part is not in it. ``mounted`` names the rods that stand on the floor by design and are
not compared with it, for example ``("base",)``, or ``("joint 1 - 2",)`` with ``radius_m``; nothing is left out without
being named, so an arm that is bolted to the floor shows a negative gap until you say so.

``self`` is the smallest gap between two parts whose distance changes with the position of the arm. Pairs with a
distance that never changes (found from random positions within the ranges) cannot collide by moving; they are listed in
``fixed`` with their gap; so cannot the neighbours in ``arm["apart"]``, which keep a distance at every angle (``apart``). Of two rods that share a joint
the piece within the sum of their radii from it is left out, as they overlap there by design; the rest is compared, so
a link that folds back onto its neighbour (less than about 60 degrees between them) shows. Where such a rod is no longer
than that piece, nothing is left to compare in this row; the pair is then named in ``left_out`` with the number of
``rows`` it concerns (a sliding joint changes that from row to row).

``things`` are the other things in the cell, a mapping of names to boxes, planes, clouds of points or triangles::

    {"table": {"plane": T}, "carton": {"box": (0.3, 0.2, 0.1), "pose": T},            # T at the centre of the box
     "scan": {"points": P, "radius_m": 0.003}, "guard": {"vertices": V, "faces": F}}

All parts are compared with all of them, the tool too; ``leave_out`` names pairs that touch by design, such as
``(("base", "table"),)``. Per thing the answer is in ``each``. A gap is the distance of the middle line of the rod less its
radius; where that line itself is in something solid it is minus the radius, so it is no depth. For points it is
never too large, but up to 0.01 mm too small. ``notes`` says what the things do not tell: a cloud nothing about the space between and behind its points,
an open surface nothing about its inside. Grippers are added by :func:`armcell.arm_with_rods`,
held parts by :func:`armcell.arm_attach`; what may touch such a part is counted in ``pairs`` as ``allowed``.

A name changes no gap: parts are told apart by their place in the arm. A name in ``mounted``, ``leave_out`` or ``touch`` means every part of the body
that has it, or all of a held part. One that means the tool and a part of the body too is refused. The rods of a held part ``bar`` are
listed as ``bar 0``, ``bar 1`` ..., as ``bar 0 (held)`` where something else has that name.

Returned: per check (``floor``, ``sheet``, ``self``, ``things``) a dict with ``gap_m``, ``index`` (row of ``q_rad``) and ``parts``;
None where nothing was asked or no pair can change; ``fixed`` (list of ``parts``, ``gap_m``), ``left_out``
(list of ``parts``, ``rows``), ``parts`` (names of all rods), ``mounted`` and ``pairs``: how many pairs were ``compared``,
``fixed``, ``apart`` and ``left_out`` in every row, together ``all``; ``left_out_in_some_rows`` counts those among the first that
were not compared everywhere. ``self_complete`` is False as soon as any pair is missing in any row: the gap in ``self`` is
then not that of the whole arm. ``rows_out_of_range`` are the rows the arm cannot take up because a joint would leave its range;
they are compared all the same, and ``notes`` says so. A coarse look with rounded rod ends, tested only at the given rows: no cables, no
gripper, no other object than those named, nothing between the rows. It does not replace the collision check of the real cell.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_carries_bar](../../../../examples/arm_carries_bar.py) — `py -3.11 examples/arm_carries_bar.py`
- [arm_effort](../../../../examples/arm_effort.py) — `py -3.11 examples/arm_effort.py`
- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`
- [arm_writes_text](../../../../examples/arm_writes_text.py) — `py -3.11 examples/arm_writes_text.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armpath.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
