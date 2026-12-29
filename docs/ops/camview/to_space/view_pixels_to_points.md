---
op: view_pixels_to_points
dim: camview
category: to_space
in: camera × keypoints × depth
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# view_pixels_to_points — CAMVIEW `to_space` op

- **データ種**: `camera × keypoints × depth` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_pixels_to_points(cam, uv, depth, *, depth_kind='z', sample='nearest') -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_pixels_to_points(cam, uv, depth, *, depth_kind='z', sample='nearest') -> 'dict'`、台帳から引くなら `opscamview.get("view_pixels_to_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画素と深さ(深さ画像か、画素ごとの値)から、世界の座標の点を求める。

``uv`` (N,2) = (列, 行)、小数でよい。``depth``: N 個の深さ、深さ画像 (H,W)、または :func:`view_render` の返り値。
0・負・NaN・inf の深さは「測れていない」。``depth_kind``: ``"z"``(光軸の向きの距離、深度カメラと描画の決まり)か
``"range"``(視線に沿った長さ、レーザー・ToF の生の値)。

深さ画像の読み方 ``sample``: ``"nearest"`` は一番近い画素の深さ。``"plane"`` は 4 画素の 1/z を一次で補間する
(ゆがみの無いカメラなら平面の上で厳密。``"range"`` の画像も、画素ごとに z に直してから補間する)。4 画素のどれかが欠ける所、最大と最小が 5 % を超えて違う所(物の縁)では、2 つの面の
間の点を作らないよう ``"nearest"`` に戻す。

返り値: ``points`` (N,3)(決まらない所は NaN)、``ok``、``reason``(N 個の文字列、決まった所は空)、``depth`` (z)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_space`)

[view_pixels_to_rays](view_pixels_to_rays.md) · [view_ray_hits](view_ray_hits.md) · [view_region_to_points](view_region_to_points.md) · [view_box_to_floor](view_box_to_floor.md) · [view_point_uncertainty](view_point_uncertainty.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
