---
op: view_carry_to_image
dim: camview
category: carry
in: camera × depth × table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# view_carry_to_image — CAMVIEW `carry` op

- **データ種**: `camera × depth × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_carry_to_image(cam, depth, views, *, tol=None) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_carry_to_image(cam, depth, views, *, tol=None) -> 'dict'`、台帳から引くなら `opscamview.get("view_carry_to_image")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

ほかのカメラの画像の番号か色を、このカメラの画素へ運ぶ。

``cam``・``depth``: 行き先のカメラと、その深さ画像。各画素が見ている 3-D の点を求め、:func:`view_carry_to_points` で
``views``(元の画像)から番号を集める。元の画像から隠れている所には付けない。3-D の物・面・点の番号をそのまま画像に
したい時は :func:`view_render` の ``object_id``・``face_id``・``point_id`` を使う。

返り値は :func:`view_carry_to_points` と同じ名前の (H,W) の画像(``label`` は決まらない所 -1、``color`` は NaN)。
``reason`` の代わりに ``why`` (H,W): 0 = 決まった、1 = この画素に深さが無い、2 = 元のどの画像からも隠れている、
3 = 元のどの画像の外でもある、4 = 同数、5 = その他(深さが合わない、理由が画像ごとに違う)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](view_carry_to_points.md) · [view_carry_to_faces](view_carry_to_faces.md)

## 同カテゴリ(`carry`)

[view_carry_to_points](view_carry_to_points.md) · [view_carry_to_faces](view_carry_to_faces.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
