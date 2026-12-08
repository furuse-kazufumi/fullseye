---
op: container_synth
dim: drive
category: granular
in: scalar
out: table
gpu: なし
examples: [poc_granular_heap_repose]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# container_synth — DRIVE `granular` op

- **データ種**: `scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.container_synth(fill_frac: 'float', surface_tilt_deg: 'float' = 0.0, rows: 'int' = 200, cols: 'int' = 160, supersample: 'int' = 8) -> 'dict'` (実装を直接呼ぶなら `import granular; granular.container_synth(fill_frac: 'float', surface_tilt_deg: 'float' = 0.0, rows: 'int' = 200, cols: 'int' = 160, supersample: 'int' = 8) -> 'dict'`、台帳から引くなら `opsdrive.get("container_synth")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

透明な容器の内側を横から見た粉の被覆率を合成する(表面は平面、傾き可)。真値 = ``fill_frac``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_granular_heap_repose](../../../../examples/poc_granular_heap_repose.py) — `py -3.11 examples/poc_granular_heap_repose.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`granular`)

[heap_volume_cone](heap_volume_cone.md) · [heap_mass](heap_mass.md) · [heap_volume_heightmap](heap_volume_heightmap.md) · [beverloo_rate](beverloo_rate.md) · [beverloo_fit](beverloo_fit.md) · [discharge_synth](discharge_synth.md) · [dispense_mass_from_video](dispense_mass_from_video.md) · [hopper_discharge_rate](hopper_discharge_rate.md)

---
*Provenance: granular.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
