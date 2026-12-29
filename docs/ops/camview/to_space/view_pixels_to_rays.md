---
op: view_pixels_to_rays
dim: camview
category: to_space
in: camera × keypoints
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# view_pixels_to_rays — CAMVIEW `to_space` op

- **データ種**: `camera × keypoints` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_pixels_to_rays(cam, uv) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_pixels_to_rays(cam, uv) -> 'dict'`、台帳から引くなら `opscamview.get("view_pixels_to_rays")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画素 (N,2)(列, 行)→ 世界の視線。

返り値: ``origin`` (3,)(カメラの位置)、``direction`` (N,3)(長さ 1)、``per_depth`` (N,3)(深さ 1 あたりの進み。
``origin + depth * per_depth`` がその深さの点)、``ok``(ゆがみの式で戻せず視線が決まらない画素は False、値は NaN)、
``in_image``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_space`)

[view_pixels_to_points](view_pixels_to_points.md) · [view_ray_hits](view_ray_hits.md) · [view_region_to_points](view_region_to_points.md) · [view_box_to_floor](view_box_to_floor.md) · [view_point_uncertainty](view_point_uncertainty.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
