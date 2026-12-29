---
op: annotate_dimension_layout
dim: annotate
category: paper
in: 
out: table
gpu: なし
examples: [paper_figure, section_dimensions]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# annotate_dimension_layout — ANNOTATE `paper` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.annotate_dimension_layout(p0, p1, offset=20.0, extension=6.0, text_gap=8.0)` (実装を直接呼ぶなら `import annotate; annotate.annotate_dimension_layout(p0, p1, offset=20.0, extension=6.0, text_gap=8.0)`、台帳から引くなら `opsannotate.get("annotate_dimension_layout")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

table(dict)を返す: 寸法線の幾何(寸法線・補助線・文字位置)を閉形式で決める。

``n`` を p0→p1 の左法線(画面座標)として、寸法線は ``p + n*offset``、補助線は
``p`` から ``p + n*(offset + sign(offset)*extension)``、文字は寸法線の中点から
``sign(offset)*n*text_gap``。``offset`` の符号で側を選ぶ。

Returns
-------
dict
    ``{"p0","p1","line":(q0,q1),"ext0","ext1","text_xy","normal",
    "angle_deg","length_px"}``。

Raises
------
ValueError
    2 点が一致(向きが無い)、非有限、offset が 0。

## 詳しい使い方ガイド

- [figure_annotation ファミリ ガイド](../guides/figure_annotation.md)

## 背景知識ガイド(この op の手前にある物理・規約)

- [dataset_conventions](../guides/dataset_conventions.md) — 学習データセット規約の知識 — COCO / YOLO / VOC と外観検査での落とし穴

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [paper_figure](../../../../examples/paper_figure.py) — `py -3.11 examples/paper_figure.py`
- [section_dimensions](../../../../examples/section_dimensions.py) — `py -3.11 examples/section_dimensions.py`

## 型が繋がる次の op(`table` を入力に取れる)

[formula_values](../formula/formula_values.md) · [result_latex](../formula/result_latex.md)

## 同カテゴリ(`paper`)

[annotate_leader_layout](annotate_leader_layout.md) · [annotate_leader](annotate_leader.md) · [annotate_markers](annotate_markers.md) · [annotate_legend](annotate_legend.md) · [annotate_dimension](annotate_dimension.md) · [annotate_angle_layout](annotate_angle_layout.md) · [annotate_angle](annotate_angle.md) · [annotate_scale_bar_layout](annotate_scale_bar_layout.md)

---
*Provenance: annotate.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
