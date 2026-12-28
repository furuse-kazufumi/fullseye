---
op: camera_conventions
dim: camview
category: camera
in: 
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# camera_conventions — CAMVIEW `camera` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.camera_conventions() -> 'list'` (実装を直接呼ぶなら `import camview; camview.camera_conventions() -> 'list'`、台帳から引くなら `opscamview.get("camera_conventions")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

今ある投影・描画の関数がどの決まりかの表(dict の list)。

各行: ``function``・``axes``・``direction``・``pixel_order``(``"uv"`` = 列, 行 / ``"row_col"``)・``note``。
:class:`CameraModel` の ``pose(axes, direction)`` にこの 2 つを渡せば、その関数に渡す 4x4 になる。
画素の中心は、どれも整数(``pixel_center="integer"``)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`camera`)

[camera_model](camera_model.md) · [camera_pose_convert](camera_pose_convert.md) · [camera_convention_find](camera_convention_find.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
