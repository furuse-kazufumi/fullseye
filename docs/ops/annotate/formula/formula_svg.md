---
op: formula_svg
dim: annotate
category: formula
in: text
out: text
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# formula_svg — ANNOTATE `formula` op

- **データ種**: `text` → `text`
- **呼び出し**: `import fullseye as fs; fs.ledger.formula_svg(latex, font_size=32, color=(0.0, 0.0, 0.0), background=None, pad=4, font_path=None)` (実装を直接呼ぶなら `import formula; formula.formula_svg(latex, font_size=32, color=(0.0, 0.0, 0.0), background=None, pad=4, font_path=None)`、台帳から引くなら `opsannotate.get("formula_svg")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

数式を SVG の文字列にする。字は全部、線(path)なので、見る側に書体が要らず、拡大しても滑らか。

引数は :func:`formula_image` と同じ。元の LaTeX は ``<title>`` に残る。

Examples
--------
>>> import formula
>>> s = formula.formula_svg(r"E = mc^2")
>>> s.startswith("<svg"), s.count("<path"), "<text" in s
(True, 5, False)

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

[formula_image](formula_image.md) · [formula_mathml](formula_mathml.md) · [op_formula](op_formula.md) · [formula_values](formula_values.md) · [annotate_formula_layout](annotate_formula_layout.md) · [annotate_formula](annotate_formula.md) · [result_latex](result_latex.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
