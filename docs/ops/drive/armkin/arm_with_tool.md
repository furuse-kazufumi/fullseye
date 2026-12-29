---
op: arm_with_tool
dim: drive
category: armkin
in: table × scalar
out: table
gpu: なし
examples: [arm_carries_bar, arm_effort, arm_picks_box, arm_to_moveit, arm_writes_text]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# arm_with_tool — DRIVE `armkin` op

- **データ種**: `table × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_with_tool(arm: 'dict', length_m: 'float', *, direction=(0.0, 0.0, 1.0), offset_m=(0.0, 0.0, 0.0)) -> 'dict'` (実装を直接呼ぶなら `import armkin; armkin.arm_with_tool(arm: 'dict', length_m: 'float', *, direction=(0.0, 0.0, 1.0), offset_m=(0.0, 0.0, 0.0)) -> 'dict'`、台帳から引くなら `opsdrive.get("arm_with_tool")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The same arm with a pen or another straight tool: the tip moves to ``offset_m + length_m * direction``.

``offset_m`` (where the tool starts) and ``direction`` (from there to the tip) are in the frame of the last link.
The z axis of the tip then points along the tool, out of its tip. A tool that is already there is replaced.

``arm["tool_start"]`` keeps where the tool starts. :func:`armpath.arm_clearance` takes the tool as a rod from there to the
tip, and what holds it as a second rod, ``"tool mount"``, straight from the origin of the last link (the flange) to the start:
a tool beside the flange does not float in the air. With ``length_m`` 0 only the tip is known, and the tool is the rod from
the flange to it.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_carries_bar](../../../../examples/arm_carries_bar.py) — `py -3.11 examples/arm_carries_bar.py`
- [arm_effort](../../../../examples/arm_effort.py) — `py -3.11 examples/arm_effort.py`
- [arm_picks_box](../../../../examples/arm_picks_box.py) — `py -3.11 examples/arm_picks_box.py`
- [arm_to_moveit](../../../../examples/arm_to_moveit.py) — `py -3.11 examples/arm_to_moveit.py`
- [arm_writes_text](../../../../examples/arm_writes_text.py) — `py -3.11 examples/arm_writes_text.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md) · [arm_ik_numeric](arm_ik_numeric.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
