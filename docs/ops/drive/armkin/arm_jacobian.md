---
op: arm_jacobian
dim: drive
category: armkin
in: table × signal
out: matrix
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# arm_jacobian — DRIVE `armkin` op

- **データ種**: `table × signal` → `matrix`
- **呼び出し**: `import fullseye as fs; fs.ledger.arm_jacobian(arm: 'dict', q_rad) -> 'np.ndarray'` (実装を直接呼ぶなら `import armkin; armkin.arm_jacobian(arm: 'dict', q_rad) -> 'np.ndarray'`、台帳から引くなら `opsdrive.get("arm_jacobian")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Jacobian of the tool tip, 6 x n: joint speeds to the speed of the tip (rows 0-2, m/s) and its turning (3-5, rad/s).

Both are in the base frame. ``(N, n)`` joint values give ``(N, 6, n)``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`matrix` を入力に取れる)

[world_camera](../world/world_camera.md) · [lidar_scan](../lidar/lidar_scan.md) · [relative_motion](../ttc/relative_motion.md) · [foe_from_motion](../ttc/foe_from_motion.md) · [flow_from_depth_motion](../ttc/flow_from_depth_motion.md) · [ttc_truth](../ttc/ttc_truth.md) · [world_materials](../terrain/world_materials.md) · [mesh_signed_volume](../terrain/mesh_signed_volume.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md) · [arm_ik_numeric](arm_ik_numeric.md)

---
*Provenance: armkin.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
