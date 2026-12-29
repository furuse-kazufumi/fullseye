---
op: shapes_drawing
dim: shape2d
category: recognition
in: shapetable
out: table
gpu: なし
examples: [shape_recognition_redraw]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# shapes_drawing — SHAPE2D `recognition` op

- **データ種**: `shapetable` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.shapes_drawing(table, title=None, digits=None, align=True, hole_table=True, scale=None)` (実装を直接呼ぶなら `import shapedraw; shapedraw.shapes_drawing(table, title=None, digits=None, align=True, hole_table=True, scale=None)`、台帳から引くなら `opsshape2d.get("shapes_drawing")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

形の表から、寸法入りの図面(:mod:`optdraw` の図の dict、table)を起こす。

Turn a shape table into a dimensioned drawing. 書き出しは ``drawing_svg(d)``・``drawing_dxf(d)``・
``drawing_raster(d)``。線分・円弧・円は、そのまま DXF の LINE・ARC・CIRCLE になる(楕円と、直線にも円弧にも
乗らない所は折れ線)。

書く物: 外形線、円と長穴の中心線(細い一点鎖線)、いちばん外側の形の全長と全幅、格子・等間隔のピッチ、
ピッチ円、形ごとの引き出し線(``4x ⌀3.00``)、位置の表(id・X・Y・寸法・角度)。確かさが ``low`` の形は
注記に理由を並べる。

Parameters
----------
table : :func:`shapefeat.detect_shapes` の表。``units_per_pixel`` があれば座標は mm(ほかの単位は mm に直す)。
    **無ければ座標は画素のままで、表題に NO SCALE と書く** —— mm を推測しない。
title : 表題(ASCII)。None なら ``SHAPES FROM IMAGE``。
digits : 寸法の小数の桁。None なら 1 画素の 1/10 が見える桁。
align : True(既定)なら、いちばん大きい形の辺が水平になるように図を回す(回した角は ``meta`` に残る)。
hole_table : 位置の表を付けるか。
scale : 紙の mm / 図の 1 単位。None なら図が 160 mm に収まる 1・2・5 の尺度。

原点は、いちばん外側の形をすべて囲む箱の左下。X は右、Y は上(画像の y とは逆)。寸法は測った値で、公差・
はめあい・板厚・材質は画像から分からないので書かない。

Raises: ValueError(表でない、形が 1 つも無い、単位が mm に直せない、表題に ASCII 以外)。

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

[detect_shapes](detect_shapes.md) · [shapes_relations](shapes_relations.md) · [shapes_image](shapes_image.md) · [shapes_text](shapes_text.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [annotate_shapes](annotate_shapes.md)

---
*Provenance: shapedraw.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
