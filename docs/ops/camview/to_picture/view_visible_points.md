---
op: view_visible_points
dim: camview
category: to_picture
in: camera × points × depth
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# view_visible_points — CAMVIEW `to_picture` op

- **データ種**: `camera × points × depth` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_visible_points(cam, points, depth, *, tol=None, normals=None) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_visible_points(cam, points, depth, *, tol=None, normals=None) -> 'dict'`、台帳から引くなら `opscamview.get("view_visible_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

世界の点が、この深さ画像のカメラから見えているか。

``depth``: (H,W) の深さ画像か :func:`view_render` の返り値(場面の全部の物を入れたもの)。``tol``: 点の深さと画像の深さの差を
同じ面とみなす幅 [世界の単位]。None なら点の深さの 0.5 %。斜めの面では 1 画素の中でも深さが変わるので、隣の画素との差
(上下・左右の小さい側)の分を足して比べる。

返り値(N 個): ``visible``・``state``(``"visible"`` / ``"hidden"`` / ``"outside the picture"`` / ``"behind the camera"`` /
``"outside the lens formula"`` / ``"no depth there"`` / ``"in front of the seen surface"`` = 画像はその点の奥を見ている。
物が動いたか、姿勢が合っていない)/ ``"facing away"``・``uv``・``depth``・``gap``(点の深さ - 画像の深さ。正なら手前に何かある)。

``normals`` (N,3)(世界、外向き)を渡すと、カメラに背を向けた点を ``"facing away"`` として除く。渡さない時、丸い物の輪郭の
すぐ裏や、薄い板の裏の点は、見えている面から ``tol`` 以内なので見えていると判定される。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_picture`)

[view_points_to_pixels](view_points_to_pixels.md) · [view_render](view_render.md) · [view_visible_share](view_visible_share.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
