---
op: annotate_shapes
dim: shape2d
category: recognition
in: image2d × shapetable
out: rgbimage
gpu: なし
examples: [shape_recognition_redraw]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# annotate_shapes — SHAPE2D `recognition` op

- **データ種**: `image2d × shapetable` → `rgbimage`
- **呼び出し**: `import fullseye as fs; fs.ledger.annotate_shapes(img, table, names=True, digits=None, font_size=12, font_path=None, margin=0, outline=True, color='emphasis', dim_color='reference', scheme='okabe_ito')` (実装を直接呼ぶなら `import shapedraw; shapedraw.annotate_shapes(img, table, names=True, digits=None, font_size=12, font_path=None, margin=0, outline=True, color='emphasis', dim_color='reference', scheme='okabe_ito')`、台帳から引くなら `opsshape2d.get("annotate_shapes")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像(image2d)に、形の表の名前と寸法を、互いに重ならない位置へ描く。

Draw names and dimensions of a shape table over the image, without overlaps. 使い方は 2 行::

    t = detect_shapes(img)
    out = annotate_shapes(img, t)

置き場所は :func:`annotate_shapes_layout` が決める(何を書くかもそちらの説明)。寸法の単位は表の ``unit`` で、
縮尺の無い表なら画素。単位は左下に 1 度だけ書く。``outline`` なら認識した形も線で重ねるので、ずれが目で
分かる: 実線は確かさ ``high``、**破線は ``low``**。返る画像は、灰色の入力でも (H, W, 3) の [0, 1]。

Parameters
----------
img : (H, W) か (H, W, 3)、[0, 1] の float か整数型。大きさは表の ``image_shape`` と同じ。
table, names, digits, font_size, font_path, margin : :func:`annotate_shapes_layout` と同じ。
outline : 認識した形の線を重ねるか。
color, dim_color, scheme : 認識した形の線と、寸法・引き出し線の色(:mod:`palette` の役割名か RGB)。

Raises: ValueError(画像と表の大きさが違う、行の欄が足りない、**文字を置く場所が無い** —— その時は文に出る
``margin`` を渡すか ``font_size`` を下げる。黙って省くことはしない)。

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [shape_recognition_redraw](../../../../examples/shape_recognition_redraw.py) — `py -3.11 examples/shape_recognition_redraw.py`

## 型が繋がる次の op(`rgbimage` を入力に取れる)

[group_pixels](../group/group_pixels.md)

## 同カテゴリ(`recognition`)

[detect_shapes](detect_shapes.md) · [shapes_relations](shapes_relations.md) · [shapes_image](shapes_image.md) · [shapes_text](shapes_text.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [shapes_drawing](shapes_drawing.md)

---
*Provenance: shapedraw.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
