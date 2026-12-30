---
op: depth_image
dim: drive
category: robot_separation
in: any
out: image2d
gpu: なし
examples: [robot_cell_separation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# depth_image — DRIVE `robot_separation` op

- **データ種**: `any` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.depth_image(camera, *, spheres=(), capsules=(), boxes=(), floor_z_mm=None)` (実装を直接呼ぶなら `import separation; separation.depth_image(camera, *, spheres=(), capsules=(), boxes=(), floor_z_mm=None)`、台帳から引くなら `opsdrive.get("depth_image")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Render centre-ray optical depths in mm, with NaN for misses or an embedded camera.
球・カプセル・箱・床に対する画素中心光線の光軸深度（mm）。交差なし、またはカメラが物体内なら NaN。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_cell_separation](../../../../examples/robot_cell_separation.py) — `py -3.11 examples/robot_cell_separation.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[flow_from_depth_motion](../ttc/flow_from_depth_motion.md) · [ttc_truth](../ttc/ttc_truth.md) · [ttc_from_flow](../ttc/ttc_from_flow.md) · [foe_from_flow](../ttc/foe_from_flow.md) · [perlin2](../terrain/perlin2.md) · [fbm_height](../terrain/fbm_height.md) · [fbm_gradient](../terrain/fbm_gradient.md) · [radial_periodogram](../terrain/radial_periodogram.md)

## 同カテゴリ(`robot_separation`)

[separation_check](separation_check.md) · [separation_picture](separation_picture.md) · [depth_noise](depth_noise.md)

---
*Provenance: separation.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
