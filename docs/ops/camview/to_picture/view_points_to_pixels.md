---
op: view_points_to_pixels
dim: camview
category: to_picture
in: camera × points
out: table
gpu: なし
examples: [camera_click_to_grasp]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# view_points_to_pixels — CAMVIEW `to_picture` op

- **データ種**: `camera × points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_points_to_pixels(cam, points) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_points_to_pixels(cam, points) -> 'dict'`、台帳から引くなら `opscamview.get("view_points_to_pixels")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

世界の点 (N,3) をカメラの画素へ。

返り値(どれも N 個、並びは入力のまま): ``uv`` (N,2) = (列, 行)、``depth`` = 光軸の向きの距離(後ろは負)、``in_front``、
``in_lens``(ゆがみの式が使える範囲。強い樽型では外の点が式の折り返しで画像の中へ戻って見えるので分ける)、``in_image``
(前にあって、画素の範囲 ``-0.5 <= u < W - 0.5`` に写る)。後ろの点と式の範囲の外の点の ``uv`` は NaN。
他の物に隠れているかは見ない(:func:`view_render` の深さと比べる)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [camera_click_to_grasp](../../../../examples/camera_click_to_grasp.py) — `py -3.11 examples/camera_click_to_grasp.py`

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_picture`)

[view_render](view_render.md) · [view_visible_points](view_visible_points.md) · [view_visible_share](view_visible_share.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
