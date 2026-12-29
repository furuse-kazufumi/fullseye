---
op: view_box_to_floor
dim: camview
category: to_space
in: camera × matrix
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# view_box_to_floor — CAMVIEW `to_space` op

- **データ種**: `camera × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_box_to_floor(cam, box_xyxy, floor_point=(0.0, 0.0, 0.0), floor_normal=(0.0, 0.0, 1.0)) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_box_to_floor(cam, box_xyxy, floor_point=(0.0, 0.0, 0.0), floor_normal=(0.0, 0.0, 1.0)) -> 'dict'`、台帳から引くなら `opscamview.get("view_box_to_floor")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

検出の矩形から、物が立つ床の上の位置と、その幅・高さを求める。

``box_xyxy`` (N,4) か (4,) = (列0, 行0, 列1, 行1)、物の縁の位置。床は ``floor_point`` を通り ``floor_normal`` を上とする平面。

仮定(これが外れると答えも外れる): 物は床に立ち、矩形の下の辺が床との境で、画像の下は床の下の向き(カメラが横倒しでない)。
``foot`` (N,3) は下の辺の中央の視線と床の交点で、**カメラに近い側の接点**。物の中心は奥行きの半分だけ奥にある。
``width``・``height`` は、``foot`` に立つカメラ向きの鉛直の板に矩形を写した幅と高さ(奥行きの無い板とみなした値)。
``distance``: カメラの真下から ``foot`` までの、床の上の距離。

``ok`` と ``reason``: 下の辺が画像の下の縁に掛かる(足元が切れている)、視線が床に当たらない(地平線より上)、床がカメラより
上にある、では値を NaN にして理由を書く。上・左右が切れている時は ``foot`` は使えるが、``height`` / ``width`` は NaN
(左右が切れると下の辺の中央もずれるので ``foot`` も NaN)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_space`)

[view_pixels_to_rays](view_pixels_to_rays.md) · [view_pixels_to_points](view_pixels_to_points.md) · [view_ray_hits](view_ray_hits.md) · [view_region_to_points](view_region_to_points.md) · [view_point_uncertainty](view_point_uncertainty.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
