---
op: shapes_text
dim: shape2d
category: recognition
in: shapetable
out: text
gpu: なし
examples: [shape_recognition_redraw]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# shapes_text — SHAPE2D `recognition` op

- **データ種**: `shapetable` → `text`
- **呼び出し**: `import fullseye as fs; fs.ledger.shapes_text(table, digits=2)` (実装を直接呼ぶなら `import shapedraw; shapedraw.shapes_text(table, digits=2)`、台帳から引くなら `opsshape2d.get("shapes_text")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

形の表を短い文字(text)にする —— 1 行に 1 つの形、最後に関係。小さな LLM に渡すための形。

One line per shape, then the relations; the coordinates needed to redraw the figure are all kept. 位置は
画素、``size`` 相当の寸法は表の単位で、先頭の行に座標の約束と縮尺を書く。確かさや残差は、``low`` の行の
理由だけを ``?`` の後に残し、ほかは省く。

書き方 / grammar::

    C1 circle c=110.35,72.99 r=15.00 in=R1 fill=0.15
    R1 rounded_rectangle c=300.00,200.00 half=250.00,150.00 angle=5.00 corner=12.00 fill=0.8
    R2 rectangle c=139.50,99.50 half=99.50,59.50 angle=0.00 fill=1 stroke=0
    P1 polygon 200.00,100.00 260.00,100.00 230.00,150.00
    F1 profile M 100.00,34.17 L 100.00,125.83 A r=50.00 c=80.00,80.00 cw 100.00,34.17 Z
    = grid C1 C2 C3 C4 nx=2 ny=2 pitch_x=400.00 pitch_y=220.00

``stroke`` は線で描いた形・線の線の明るさ(位置と寸法は線の中心)。``M`` は始点、``L`` は直線の終点、``A`` は円弧(半径・中心・cw = 画面で時計回り / ccw・終点)、``P`` は折れ線の
点、``Z`` は閉じる。*digits* は小数の桁(明るさは有効 3 桁)。

Raises: ValueError(表でない、行の欄が足りない、digits が負)。

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [shape_recognition_redraw](../../../../examples/shape_recognition_redraw.py) — `py -3.11 examples/shape_recognition_redraw.py`

## 型が繋がる次の op(`text` を入力に取れる)

—

## 同カテゴリ(`recognition`)

[detect_shapes](detect_shapes.md) · [shapes_relations](shapes_relations.md) · [shapes_image](shapes_image.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [annotate_shapes](annotate_shapes.md) · [shapes_drawing](shapes_drawing.md)

---
*Provenance: shapedraw.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
