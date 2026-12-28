---
op: view_carry_to_faces
dim: camview
category: carry
in: table × mesh
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# view_carry_to_faces — CAMVIEW `carry` op

- **データ種**: `table × mesh` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_carry_to_faces(views, V, F, *, tol=None) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_carry_to_faces(views, V, F, *, tol=None) -> 'dict'`、台帳から引くなら `opscamview.get("view_carry_to_faces")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像の番号か色を、何枚でもまとめて、メッシュの面 1 枚ずつへ運ぶ。

``views``・``tol``・決まり方は :func:`view_carry_to_points` と同じ。画像ごとに、その面が写っていて手前に何も無い画素の
多数決(色は平均)で 1 票を作り、画像の間で多数決する。1 画素にも満たない面は、重心が見えていればその画素で票を作る。

返り値(面ごと): ``label``(決まらない面は -1)か ``color``・``n_views``・``n_agree``・``n_disagree``・``ok``・``reason``・
``n_pixels``(見えた画素の合計)・``mixed``(画像の中で票が割れた画素の割合。大きい面に 2 つの物が写っている印)。
1 つの画像の中で同数の時は、その画像は票を出さない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](view_carry_to_points.md) · [view_carry_to_image](view_carry_to_image.md)

## 同カテゴリ(`carry`)

[view_carry_to_points](view_carry_to_points.md) · [view_carry_to_image](view_carry_to_image.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
