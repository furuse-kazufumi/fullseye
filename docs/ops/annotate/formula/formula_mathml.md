---
op: formula_mathml
dim: annotate
category: formula
in: text
out: text
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# formula_mathml — ANNOTATE `formula` op

- **データ種**: `text` → `text`
- **呼び出し**: `import fullseye as fs; fs.ledger.formula_mathml(latex, display=True)` (実装を直接呼ぶなら `import formula; formula.formula_mathml(latex, display=True)`、台帳から引くなら `opsannotate.get("formula_mathml")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

数式を HTML に置ける ``<math>`` 要素(MathML)の文字列にする。``display=False`` は文の中に置く形。

Examples
--------
>>> import formula
>>> "<mfrac><mrow><mn>1</mn></mrow><mrow><mn>2</mn></mrow></mfrac>" in formula.formula_mathml(r"\frac{1}{2}")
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

- (まだありません)

## 型が繋がる次の op(`text` を入力に取れる)

[measure_text](../text/measure_text.md) · [text_box](../text/text_box.md) · [leader_line](../pointer/leader_line.md) · [annotate_text_path_layout](../paper/annotate_text_path_layout.md) · [annotate_text_path](../paper/annotate_text_path.md) · [annotate_table_layout](../paper/annotate_table_layout.md) · [annotate_table](../paper/annotate_table.md) · [formula_image](formula_image.md)

## 同カテゴリ(`formula`)

[formula_image](formula_image.md) · [formula_svg](formula_svg.md) · [op_formula](op_formula.md) · [formula_values](formula_values.md) · [annotate_formula_layout](annotate_formula_layout.md) · [annotate_formula](annotate_formula.md) · [result_latex](result_latex.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
