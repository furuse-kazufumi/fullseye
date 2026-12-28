---
op: arm_ik_numeric
dim: drive
category: armkin
in: table × matrix
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# arm_ik_numeric — DRIVE `armkin` op

- **データ種**: `table × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_ik_numeric(arm: 'dict', tip_pose, *, task: 'str' = 'pose', start_rad=None, starts: 'int' = 24, pos_tol_m: 'float' = 1e-07, ang_tol_rad: 'float' = 1e-06, singular_tol: 'float' = 1e-06, iterations: 'int' = 150, seed: 'int' = 0) -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_ik_numeric(arm: 'dict', tip_pose, *, task: 'str' = 'pose', start_rad=None, starts: 'int' = 24, pos_tol_m: 'float' = 1e-07, ang_tol_rad: 'float' = 1e-06, singular_tol: 'float' = 1e-06, iterations: 'int' = 150, seed: 'int' = 0) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_ik_numeric")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Inverse kinematics by search, for any robot arm in a row (7 joints, sliding joints): one set of joint values, or none.

``task`` says what must agree: ``"pose"`` (position and orientation), ``"axis"`` (position and the direction of the
tool, turning about it is free: a pen) or ``"position"``. The search is damped least squares inside the joint
ranges, first from ``start_rad`` (else the middle of the ranges), then from ``starts - 1`` random ones (``seed``).

An answer is given only when the tip is within ``pos_tol_m`` and ``ang_tol_rad``. Otherwise ``q_rad`` is nan and
``why`` is ``unreachable`` (further than the stretched arm), ``limit`` (found only outside the ranges) or ``not_found``.
``smallest`` is the nearness of the answer to a singular position, the smallest singular value of the task (0 = a
direction of motion is lost; compare :func:`arm_manipulability`). An answer below ``singular_tol`` is put aside while
other starts are tried, and returned if there is no better one: it does reach the pose, but look at ``smallest``.
``not_found`` is no proof that no answer exists. ``error_m`` and ``error_rad`` are those of the best try, in every
case. ``(N, 4, 4)`` poses are solved one after another, each starting from the answer before it.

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
