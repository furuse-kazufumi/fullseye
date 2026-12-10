---
op: flight_ode
dim: drive
category: ball
in: table
out: table
gpu: なし
examples: [gallery_drive_ballistics, gallery_drive_kendama_racket, poc_ball_bounce, poc_cd_spin_joint, poc_table_tennis_bounce, poc_table_tennis_spin, poc_video_physics_consistency]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# flight_ode — DRIVE `ball` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.flight_ode(p0, v0, omega, bp: 'dict', t_end: 'float', dt: 'float' = 0.001) -> 'dict'` (実装を直接呼ぶなら `import ballistics; ballistics.flight_ode(p0, v0, omega, bp: 'dict', t_end: 'float', dt: 'float' = 0.001) -> 'dict'`、台帳から引くなら `opsdrive.get("flight_ode")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

重力 + 抗力 + マグヌス(+ スピン減衰)の RK4。返り値 ``{"t" (N,), "p" (N, 3), "v" (N, 3), "omega" (N, 3)}``
(t = 0, dt, …, ≤ t_end)。真空(rho = 0)なら :func:`flight_vacuum` と一致(門)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery_drive_ballistics](../../../../examples/gallery_drive_ballistics.py) — `py -3.11 examples/gallery_drive_ballistics.py`
- [gallery_drive_kendama_racket](../../../../examples/gallery_drive_kendama_racket.py) — `py -3.11 examples/gallery_drive_kendama_racket.py`
- [poc_ball_bounce](../../../../examples/poc_ball_bounce.py) — `py -3.11 examples/poc_ball_bounce.py`
- [poc_cd_spin_joint](../../../../examples/poc_cd_spin_joint.py) — `py -3.11 examples/poc_cd_spin_joint.py`
- [poc_table_tennis_bounce](../../../../examples/poc_table_tennis_bounce.py) — `py -3.11 examples/poc_table_tennis_bounce.py`
- [poc_table_tennis_spin](../../../../examples/poc_table_tennis_spin.py) — `py -3.11 examples/poc_table_tennis_spin.py`
- [poc_video_physics_consistency](../../../../examples/poc_video_physics_consistency.py) — `py -3.11 examples/poc_video_physics_consistency.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`ball`)

[ball_params](ball_params.md) · [impact_params](impact_params.md) · [flight_vacuum](flight_vacuum.md) · [flight_simulate](flight_simulate.md) · [flight_state_at](flight_state_at.md) · [magnus_lift_coefficient](magnus_lift_coefficient.md) · [drag_coefficient_sphere](drag_coefficient_sphere.md) · [bounce](bounce.md)

---
*Provenance: ballistics.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
