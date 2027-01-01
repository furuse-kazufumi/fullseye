---
op: least_effort_pose
dim: drive
category: armkin
in: table × matrix × signal × matrix
out: table
gpu: なし
examples: [arm_effort]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# least_effort_pose — DRIVE `armkin` op

- **データ種**: `table × matrix × signal × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.least_effort_pose(arm, tip_pose, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665, torque_scale_Nm=None, motion_weight=0.01, start_rad=None, fixed_joints=(), task_mask=None, pos_tol_m=1e-07, ang_tol_rad=1e-07, near_cost_slack=0.0)` (実装を直接呼ぶなら `import jointeffort; jointeffort.least_effort_pose(arm, tip_pose, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665, torque_scale_Nm=None, motion_weight=0.01, start_rad=None, fixed_joints=(), task_mask=None, pos_tol_m=1e-07, ang_tol_rad=1e-07, near_cost_slack=0.0)`、台帳から引くなら `opsdrive.get("least_effort_pose")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

手先の目標を満たす腕の姿勢を重力と移動で選ぶ。Choose a posture that reaches the target with low effort.

For a full (4, 4) world-frame pose use a closed-form six-revolute arm of armkin or a seven-revolute arm
with a spherical shoulder and wrist and centred elbow (e.g. iiwa). Finite joint limits are required.
Six-axis discrete branches include every legal turn. Continuous singular families and the seven-axis elbow
circle are sampled and locally refined. Other joint counts and partial tasks use sampled numerical IK.
七軸の肘円と特異姿勢の連続解は標本探索であり、大域最適の保証はない。部分拘束も数値探索となる。

fixed_joints holds zero-based indices at their exact start_rad value (zero by default).
A (3,) tip_pose selects position only. Pose validation uses the rounding tolerance of arm_ik_numeric.
姿勢入力の丸め誤差は arm_ik_numeric と同じ許容幅で検査する。
task_mask can select individual world translation and rotation-vector components.
Every candidate is rechecked against pos_tol_m, ang_tol_rad and the joint limits. A failed
search gives reached=False, NaN angles/cost/torque, and an empty candidates list. Sampled misses are
described as non-exhaustive in note.
許容誤差と全関節の範囲を再検査する。解が見つからない場合は reached=False。標本探索の失敗は note に明記する。

candidates are sorted by cost and include the signed torque, travelled angle norm and both cost parts.
runner_up and cost_lead compare the first two in cost order. A positive near_cost_slack selects the least
travelling candidate within that absolute cost of the best.候補の内訳・次点との費用差・始点に近い姿勢を返す。

``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
``reasons`` lists why an answer is undecided and is empty when nothing is left open.
``fullseye.explain_result(result, lang="en")`` puts it into words.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_effort](../../../../examples/arm_effort.py) — `py -3.11 examples/arm_effort.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: jointeffort.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
