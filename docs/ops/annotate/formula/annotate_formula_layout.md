---
op: annotate_formula_layout
dim: annotate
category: formula
in: text
out: table
gpu: なし
examples: [measured_formula_report]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# annotate_formula_layout — ANNOTATE `formula` op

- **データ種**: `text` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.annotate_formula_layout(latex, xy, anchor='lt', font_size=20, pad=6, outline=0, font_path=None)` (実装を直接呼ぶなら `import formula; formula.annotate_formula_layout(latex, xy, anchor='lt', font_size=20, pad=6, outline=0, font_path=None)`、台帳から引くなら `opsannotate.get("annotate_formula_layout")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

:func:`annotate_formula` が描く場所を、描かずに返す。

Returns
-------
dict
    ``rect`` = 板と空きを含む ``(x, y, w, h)``、``ink_rect`` = 字だけの矩形、``baseline`` = 式の基線の行。横の文字と高さをそろえるのに使う。

Examples
--------
>>> import formula
>>> lay = formula.annotate_formula_layout("E = mc^2", (100, 50), anchor="cm")
>>> x, y, w, h = lay["rect"]
>>> abs(x + w / 2 - 100) <= 1 and abs(y + h / 2 - 50) <= 1
True

## 詳しい使い方ガイド

- [figure_annotation ファミリ ガイド](../guides/figure_annotation.md)

## 背景知識ガイド(この op の手前にある物理・規約)

- [dataset_conventions](../guides/dataset_conventions.md) — 学習データセット規約の知識 — COCO / YOLO / VOC と外観検査での落とし穴

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [measured_formula_report](../../../../examples/measured_formula_report.py) — `py -3.11 examples/measured_formula_report.py`

## 型が繋がる次の op(`table` を入力に取れる)

[formula_values](formula_values.md) · [result_latex](result_latex.md)

## 同カテゴリ(`formula`)

[formula_image](formula_image.md) · [formula_svg](formula_svg.md) · [formula_mathml](formula_mathml.md) · [op_formula](op_formula.md) · [formula_values](formula_values.md) · [annotate_formula](annotate_formula.md) · [result_latex](result_latex.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
