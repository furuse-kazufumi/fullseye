---
op: annotate_shapes_layout
dim: shape2d
category: recognition
in: shapetable
out: table
gpu: なし
examples: [shape_recognition_redraw]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# annotate_shapes_layout — SHAPE2D `recognition` op

- **データ種**: `shapetable` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.annotate_shapes_layout(table, names=True, digits=None, font_size=12, font_path=None, margin=0)` (実装を直接呼ぶなら `import shapedraw; shapedraw.annotate_shapes_layout(table, names=True, digits=None, font_size=12, font_path=None, margin=0)`、台帳から引くなら `opsshape2d.get("annotate_shapes_layout")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

形の表から、名前と寸法の**置き場所だけ**を決める(table)。描くのは :func:`annotate_shapes`。

Decide where every name, size, leader and dimension line goes; nothing is drawn. 文字の枠は互いに重ならず、
引き出し線は文字と他の引き出し線を横切らない。形の線は、避けられる限り避ける。

何を書くか: 同じ寸法の組は代表の 1 つに ``4x Ø30.0`` と書き、残りは名前だけにする。いちばん外側の長方形・
輪郭は縦横を寸法線で、格子と等間隔の並びはピッチを寸法線で書く。確かさが ``low`` の形は名前に ``?`` を付ける。

Parameters
----------
names : False なら名前(C1 …)を書かず、寸法だけにする。
digits : 寸法の小数の桁。None なら 1 画素の 1/10 が見える桁。
font_size, font_path : 文字(:func:`annotate.measure_text` と同じ)。
margin : 画像の外側に足す余白 [px]。部品が画面いっぱいで置き場が無い時に増やす。

Returns
-------
dict: ``image_shape``(余白を含む)、``margin``、``labels``(``id``・``text``・``box`` = [x, y, 幅, 高さ]・
``leader`` = [始点, 終点] か None)、``dimensions``(``id``・``text``・``value``・``box``・``p0``・``p1``・
``line``)、``rings``(円周に並ぶ組のピッチ円)、``unplaced``(置けなかった物の ``id`` と ``text``)、``font_size``。
座標は余白を足した後の画像の画素。

Raises: ValueError(表でない、行の欄が足りない、margin が負、文字の部品が無い)。

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [shape_recognition_redraw](../../../../examples/shape_recognition_redraw.py) — `py -3.11 examples/shape_recognition_redraw.py`

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](../select/select_rows.md) · [group_kmeans](../group/group_kmeans.md) · [group_density](../group/group_density.md) · [group_mixture](../group/group_mixture.md) · [group_count](../group/group_count.md) · [group_assign](../group/group_assign.md)

## 同カテゴリ(`recognition`)

[detect_shapes](detect_shapes.md) · [shapes_relations](shapes_relations.md) · [shapes_image](shapes_image.md) · [shapes_text](shapes_text.md) · [annotate_shapes](annotate_shapes.md) · [shapes_drawing](shapes_drawing.md)

---
*Provenance: shapedraw.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
