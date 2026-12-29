---
op: arm_ik_pen
dim: drive
category: armkin
in: table × points × vector
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# arm_ik_pen — DRIVE `armkin` op

- **データ種**: `table × points × vector` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_ik_pen(arm: 'dict', points_m, direction, *, rolls: 'int' = 36, near_rad=None) -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_ik_pen(arm: 'dict', points_m, direction, *, rolls: 'int' = 36, near_rad=None) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_ik_pen")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Inverse kinematics for a pen: the tip at each point, the pen along ``direction``, turned about itself as it likes.

``points_m`` is ``(3,)`` or ``(N, 3)``, ``direction`` one vector or one per point; it points out of the tip, that is
into the paper. The turn about the pen is free, which is used: for an arm with a closed form ``rolls`` turns are
tried with all branches of :func:`arm_ik`; for another arm the search of :func:`arm_ik_numeric` leaves it out.

Returned per point: ``q_rad`` (n; nan without an answer) and ``why``, and all ``candidates_rad`` (K x n, nan where
there is none), from which a path can choose. ``q_rad`` is the candidate nearest to ``near_rad`` (largest joint
difference) if that is given, else the one furthest from a singular position. With ``near_rad`` every candidate is
given with the full turns that bring it nearest within the ranges (a joint at 200 degrees stays there and is not moved
to -160), and the turn about the pen that the arm has there is among those tried. Without it the angles are those of
:func:`arm_ik`, in (-180, 180] degrees where the range allows. ``roll_rad`` (K) is the turn of each
candidate, counted from an arbitrary but fixed direction (N x K if ``near_rad`` and one ``direction`` per point are
given); nan for the search. ``smallest`` is how near ``q_rad`` is to a singular position for a pen (smallest singular value
of ``"axis"`` in :func:`arm_ik_numeric`; 0 = a direction of motion is lost): an answer near one is given, so look at it.
``reason_count`` and ``try_search`` are those of :func:`arm_ik`, over all turns and branches: with ``try_search`` True,
``arm_ik_numeric(..., task="axis")`` may find an answer that is missing here.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
