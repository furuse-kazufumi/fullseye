---
op: arm_release
dim: drive
category: armkin
in: table × any × any × signal
out: table
gpu: なし
examples: [arm_carries_bar]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_release — DRIVE `armkin` op

- **データ種**: `table × any × any × signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_release(arm: 'dict', things, name: 'str', q_rad) -> 'dict'` (実装を直接呼ぶなら `import armcell; armcell.arm_release(arm: 'dict', things, name: 'str', q_rad) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_release")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The moment of letting go: what the arm holds becomes a thing in the cell again, where the arm has brought it.

Returned: ``arm`` (without it) and ``things`` (with it, at the place it has with the arm at ``q_rad``), for the motions that follow. It
is taken to stay there: nothing falls or tips over in this calculation.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_carries_bar](../../../../examples/arm_carries_bar.py) — `py -3.11 examples/arm_carries_bar.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: armcell.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
