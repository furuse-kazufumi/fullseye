---
op: shapes_image
dim: shape2d
category: recognition
in: shapetable
out: image2d
gpu: なし
examples: [shape_recognition_redraw]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# shapes_image — SHAPE2D `recognition` op

- **データ種**: `shapetable` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.shapes_image(table, style='fill', line_width=1.5)` (実装を直接呼ぶなら `import shapedraw; shapedraw.shapes_image(table, style='fill', line_width=1.5)`、台帳から引くなら `opsshape2d.get("shapes_image")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

形の表から図を画像(image2d)に描き直す。元の画像は要らない。

Redraw the picture from a shape table alone. ``style="fill"`` は、表の ``fill``(中の明るさ)と
``background`` で大きい形から順に塗る —— 元の画像との差が、そのまま認識のずれと見落としになる。
``style="outline"`` は白地(1.0)に黒(0.0)の線画。

Parameters
----------
table : :func:`shapefeat.detect_shapes` の表、または同じ欄を持つ dict(最小の行はモジュールの説明)。
style : ``"fill"`` か ``"outline"``。
line_width : 線の太さ [px] (outline の全部と、fill で塗れない開いた線)。

Returns
-------
(H, W) か、``fill`` が 3 つ組なら (H, W, 3) の float。明るさは元の画像の単位のまま。画素の縁は面積の割合で
塗る(ぼけは足さない)。``image_shape`` が無ければ、形が入る大きさ + 10 画素。

線で描いた形と線(``stroke`` のある行、:func:`shapefeat.detect_shapes` の ``line_drawing``)は、中を ``fill`` で
塗ってから ``stroke`` の明るさで *line_width* の線を描く。
開いた線は面にならない。両端が画像の縁に着く線(画面からはみ出した部品)は縁で閉じて、``right`` / ``left``
(進む向きの右手・左手の明るさ)のうち今の下地と違う方を塗る。それ以外の開いた線は細い線で描く。
``fill`` の無い行は、外側から数えて奇数番目を ``1``、偶数番目を ``0`` で塗る。数えるのは、その形の輪郭全体を
囲む形だけ(一部が重なる形は数えない)。

Raises: ValueError(表でない、行の欄が足りない・有限でない、style が違う、上限を超える: 1 辺 20000 px・
4000 万画素、行 1 万、1 行の点・区間 10 万、座標と寸法 80000 px)。

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [shape_recognition_redraw](../../../../examples/shape_recognition_redraw.py) — `py -3.11 examples/shape_recognition_redraw.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[warp_tps_image](../morph/warp_tps_image.md) · [warp_piecewise_affine](../morph/warp_piecewise_affine.md) · [blend](../morph/blend.md) · [morph](../morph/morph.md) · [morph_sequence](../morph/morph_sequence.md) · [detect_shapes](detect_shapes.md) · [annotate_shapes](annotate_shapes.md)

## 同カテゴリ(`recognition`)

[detect_shapes](detect_shapes.md) · [shapes_relations](shapes_relations.md) · [shapes_text](shapes_text.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [annotate_shapes](annotate_shapes.md) · [shapes_drawing](shapes_drawing.md)

---
*Provenance: shapedraw.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
