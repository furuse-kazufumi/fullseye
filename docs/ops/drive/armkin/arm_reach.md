---
op: arm_reach
dim: drive
category: armkin
in: table × matrix
out: table
gpu: なし
examples: [arm_picks_box]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_reach — DRIVE `armkin` op

- **データ種**: `table × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_reach(arm: 'dict', tip_pose, where=None, *, task: 'str' = 'pose', sort: 'str' = '-smallest', values=None, start_rad=None, rolls: 'int' = 12, floor_z_m=None, sheet_pose=None, sheet_size_m=None, tool_radius_m: 'float' = 0.005, radius_m=None, mounted=(), things=None, leave_out=(), reasons: 'int' = 100) -> 'dict'` (実装を直接呼ぶなら `import armreach; armreach.arm_reach(arm: 'dict', tip_pose, where=None, *, task: 'str' = 'pose', sort: 'str' = '-smallest', values=None, start_rad=None, rolls: 'int' = 12, floor_z_m=None, sheet_pose=None, sheet_size_m=None, tool_radius_m: 'float' = 0.005, radius_m=None, mounted=(), things=None, leave_out=(), reasons: 'int' = 100) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_reach")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Which of many poses can the arm take up, how well, and why not the others: one table, a condition, the best first.

Parameters
----------
arm : dict
    From ``arm_preset``, ``arm_from_urdf`` or ``arm_from_dh``, with the tool (``arm_with_tool``).
tip_pose : (N, 4, 4) or (4, 4)
    Wanted poses of the tip, as seen from the frame in which the base of the arm is given, z pointing out of the tool.
    ``grasp_pose`` has its approach along x and the jaws along y; ``grasp_pose(g)[:, [1, 2, 0, 3]]`` is the same with the
    approach along z and the jaws along x.
where : str or mapping, optional
    Condition over the columns, in the language of ``object_select``: ``"smallest > 0.05 and margin_deg > 10 and gap_m > 0.02"``,
    ``"gap_m > 0.02 then top(score, 5)"``. Without it every reachable pose is kept, also one whose gap is negative.
task : str
    ``"pose"``, or ``"axis"``: turning about z of the tip is free (a suction cup, a pen); ``rolls`` turns are tried.
sort : str
    The column to sort by, ``"-"`` in front = large first. It decides the order and which answer of a pose is shown.
values : mapping, optional
    Columns of your own, one value per pose, such as ``{"score": [...]}``; for ``where`` and ``sort``.
start_rad : (n,), optional
    Where the arm stands. Every answer is then given with the full turns nearest to it, and ``move_deg`` is the largest
    turn of a joint to get there.
floor_z_m, sheet_pose, sheet_size_m, tool_radius_m, radius_m, mounted, things, leave_out
    As in ``arm_clearance``. Without a ``body`` in the arm and without ``radius_m`` no gap is computed and ``notes`` says so.
reasons : int
    For so many of the dropped poses the reason is put into words.

Returns
-------
dict
    ``found``, ``poses`` (numbers of the kept poses, best first), ``best`` (the first, or None), ``q_rad`` (N x n, nan where
    there is no answer) and ``table``, both with one row per wanted pose in the order given, so that ``q_rad[best]`` belongs to
    ``tip_pose[best]``. Further ``dropped``, ``undecided`` (dropped as a value was missing), ``reasons`` (number to words),
    ``units``, ``condition`` and ``notes``: what was **not** looked at.

    Columns: ``reachable``, ``why`` (``ok``, ``unreachable``, ``limit``, ``singular``, ``not_found``), ``answers`` (how many),
    ``smallest`` (smallest singular value of the task, 0 = singular), ``margin_deg`` and ``margin_joint`` (room to the nearest
    end of a joint range, and of which joint), ``move_deg``; ``floor_m``, ``sheet_m``, ``self_m``, ``things_m``, their least ``gap_m`` (negative =
    goes through), ``gap_between`` (which parts) and ``gap_complete`` (False: a pair of parts could not be compared). Sliding
    joints have ``margin_m``, ``margin_slide`` and ``move_m``.

Notes
-----
A pose without an answer is never kept. A pose often has several answers (elbow up or down). The condition is asked of **every** answer, and a pose stays if one
of them satisfies it; shown is the best of those by ``sort``, with answers that go through something behind all others.
From the first step on (``then``) that compares rows with each other (``top``, ``bottom``, ``nearest``, ``like``, ``outlier``) the
condition is asked of the poses, each with the answer chosen so far.

A pose at a singular position counts as reachable, with ``smallest`` near 0; such answers are searched for only where there is
no other. An arm without a closed form gets one answer
per pose from a search, and ``not_found`` is then no proof. The way to the pose is not looked at, only the pose itself, and
only the parts named above: nothing else in the cell. Not for any decision about the safety of people.

Examples
--------
>>> import numpy as np
>>> import fullseye as fs
>>> T = np.tile(np.diag([1.0, -1.0, -1.0, 1.0]), (3, 1, 1))      # straight down
>>> T[:, :3, 3] = [[0.4, 0.2, 0.1], [0.5, 0.0, 0.2], [1.5, 0.0, 0.2]]
>>> r = fs.ledger.arm_reach(fs.ledger.arm_preset("ur5e"), T, "margin_deg > 20", sort="-gap_m")
>>> sorted(r["poses"].tolist()), r["reasons"][2].split(":")[0]
([0, 1], 'unreachable')

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_picks_box](../../../../examples/arm_picks_box.py) — `py -3.11 examples/arm_picks_box.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armreach.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
