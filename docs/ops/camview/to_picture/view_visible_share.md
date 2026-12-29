---
op: view_visible_share
dim: camview
category: to_picture
in: camera × mesh
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# view_visible_share — CAMVIEW `to_picture` op

- **データ種**: `camera × mesh` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_visible_share(cam, objects) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_visible_share(cam, objects) -> 'dict'`、台帳から引くなら `opscamview.get("view_visible_share")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

物ごとに、見えている・隠れている・画面の外の割合と、何に隠されているかを出す。

``objects`` は :func:`view_render` と同じ。物を 1 つだけで描いた時の画素(画面の外まで広げて数える)を全体とし、それを
見えている・他の物に隠れている・画面の外、の 3 つに分ける。画素で数えるので「カメラから見た面積」の割合で、裏側の面は
数えない。

返り値: ``objects`` = dict の list(渡した順): ``id``・``kind``・``name``・``visible``・``hidden``・``outside``・``total``
(画素数)・``share`` = visible / total(分からない時は NaN)・``hidden_by``({隠している物の番号: 画素数})・``state``・
``reason``。``state``: ``"visible"``(全部)/ ``"partly hidden"`` / ``"cut by the picture edge"`` /
``"partly hidden and cut by the picture edge"`` / ``"hidden"`` / ``"outside the picture"`` / ``"behind the camera"`` /
``"too small"``(1 画素にも当たらない)。ほかに ``view``(全部を描いた :func:`view_render` の返り値)。

``share`` が NaN になる時: 限りない平面、3DGS、カメラの面をまたぐ物・ゆがみの式の外まで広がる物・画面の 3 倍より大きくはみ出す物
(全体の画素数が決まらない)。``visible`` と ``hidden`` はその時も正しい。3DGS は ``visible`` だけで、他は -1。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_picture`)

[view_points_to_pixels](view_points_to_pixels.md) · [view_render](view_render.md) · [view_visible_points](view_visible_points.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
