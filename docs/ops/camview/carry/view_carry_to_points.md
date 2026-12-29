---
op: view_carry_to_points
dim: camview
category: carry
in: table × points
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# view_carry_to_points — CAMVIEW `carry` op

- **データ種**: `table × points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_carry_to_points(views, points, *, tol=None, normals=None) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_carry_to_points(views, points, *, tol=None, normals=None) -> 'dict'`、台帳から引くなら `opscamview.get("view_carry_to_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像の番号か色を、点群の点へ運ぶ(何枚でも)。

``views``: ``[(camera, image, depth), ...]``。``image`` は番号の画像(整数 (H,W)、番号は 0 以上)か色の画像 (H,W,3)
(0..1、uint8 は 255 で割る)。``depth`` はそのカメラの深さ画像。深さが要るのは、隠れた点に手前の物の番号を付けないため
(見えているかは :func:`view_visible_points`、``tol``・``normals`` も同じ。法線があれば渡すと、輪郭のすぐ裏の点に
隣の物の番号が付かない)。

番号: 点が見えている画像ごとに 1 票、多数決。番号は振り直さない。0(何も無い)も画像の答えなので 1 票に数える。
返り値(N 個): ``label``(**決まらない点は -1**: どの画像にも見えないか、同数)・``n_views``(見えていた画像の数)・
``n_agree``(選んだ番号の票)・``n_disagree``(食い違った票)・``ok``・``reason``・``n_hidden``・``n_outside``。
色: ``color`` (N,3) は見えた画像の平均、``spread`` は画像の間の標準偏差(3 色の最大)、見えない点は NaN。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_faces](view_carry_to_faces.md) · [view_carry_to_image](view_carry_to_image.md)

## 同カテゴリ(`carry`)

[view_carry_to_faces](view_carry_to_faces.md) · [view_carry_to_image](view_carry_to_image.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
