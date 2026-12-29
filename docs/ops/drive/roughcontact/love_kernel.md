---
op: love_kernel
dim: drive
category: roughcontact
in: scalar × scalar × scalar × scalar
out: matrix
gpu: なし
examples: [poc_rough_contact_scratch]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# love_kernel — DRIVE `roughcontact` op

- **データ種**: `scalar × scalar × scalar × scalar` → `matrix`
- **呼び出し**: `import fullseye as fs; fs.ledger.love_kernel(nr, nc, pixel_mm, E_star_MPa)` (実装を直接呼ぶなら `import roughcontact; roughcontact.love_kernel(nr, nc, pixel_mm, E_star_MPa)`、台帳から引くなら `opsdrive.get("love_kernel")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

正方画素の半空間コンプライアンスを倍寸の FFT 格子で返す。

Return the square-cell half-space compliance for a doubled FFT grid.

Inputs are row/column counts, a scalar pitch in mm and the effective modulus
in MPa. Entries are displacements in mm due to 1 MPa uniformly applied over
one pixel (Love's integral). The zero offset is at [0, 0]. This uses a
homogeneous elastic half-space and a normal load on square pixels.

行列の画素数、正方画素のピッチ [mm]、有効弾性率 [MPa] を受け取る。
一画素に一様な 1 MPa を載せた変位 [mm] を Love の積分で求め、
倍寸の FFT 配列で返す。[0, 0] が原点。等質弾性半空間の法線荷重に限る。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_rough_contact_scratch](../../../../examples/poc_rough_contact_scratch.py) — `py -3.11 examples/poc_rough_contact_scratch.py`

## 型が繋がる次の op(`matrix` を入力に取れる)

[world_camera](../world/world_camera.md) · [lidar_scan](../lidar/lidar_scan.md) · [relative_motion](../ttc/relative_motion.md) · [foe_from_motion](../ttc/foe_from_motion.md) · [flow_from_depth_motion](../ttc/flow_from_depth_motion.md) · [ttc_truth](../ttc/ttc_truth.md) · [world_materials](../terrain/world_materials.md) · [mesh_signed_volume](../terrain/mesh_signed_volume.md)

## 同カテゴリ(`roughcontact`)

[rough_contact](rough_contact.md)

---
*Provenance: roughcontact.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
