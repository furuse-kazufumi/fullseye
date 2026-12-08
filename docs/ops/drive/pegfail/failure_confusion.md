---
op: failure_confusion
dim: drive
category: pegfail
in: any × any
out: table
gpu: なし
examples: [poc_peg_failure_recovery]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# failure_confusion — DRIVE `pegfail` op

- **データ種**: `any × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.failure_confusion(true_cls, pred_cls, classes=('nominal', 'chamfer_sliding', 'missed_hole', 'wrong_hole', 'wedging', 'jamming', 'blocked_hole', 'seated', 'unknown')) -> 'dict'` (実装を直接呼ぶなら `import pegfail; pegfail.failure_confusion(true_cls, pred_cls, classes=('nominal', 'chamfer_sliding', 'missed_hole', 'wrong_hole', 'wedging', 'jamming', 'blocked_hole', 'seated', 'unknown')) -> 'dict'`、台帳から引くなら `opsdrive.get("failure_confusion")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

混同行列と正答率: 行 = 注入(真)のクラス、列 = 分類。``classes`` の外の名は ValueError(綴り壊し)。
返り: ``matrix``(n, n) int、``classes``、``accuracy``、``n``、``per_class_recall``(真の各クラスの再現率、無い行は nan)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_peg_failure_recovery](../../../../examples/poc_peg_failure_recovery.py) — `py -3.11 examples/poc_peg_failure_recovery.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`pegfail`)

[insertion_failure_table](insertion_failure_table.md) · [insertion_failure_validate](insertion_failure_validate.md) · [insertion_signature](insertion_signature.md) · [insertion_failure_classify](insertion_failure_classify.md) · [insertion_recovery_primitive](insertion_recovery_primitive.md) · [jamming_parallelogram_planar](jamming_parallelogram_planar.md) · [jamming_force_check](jamming_force_check.md) · [wedging_risk](wedging_risk.md)

---
*Provenance: pegfail.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
