---
op: op_formula
dim: annotate
category: formula
in: text
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# op_formula — ANNOTATE `formula` op

- **データ種**: `text` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.op_formula(op, arguments=None)` (実装を直接呼ぶなら `import formula; formula.op_formula(op, arguments=None)`、台帳から引くなら `opsannotate.get("op_formula")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

op の説明の数式を LaTeX で返す(記号がどの引数かの表と、要る package も)。

Parameters
----------
op : str
    op の名前。式を持つ op はまだ一部だけ(:data:`OP_FORMULAS`)。
arguments : dict or None
    op に渡した引数。引数で計算が変わる op では、その引数で成り立つ式だけを返す(省いた引数は op の既定値と見なす)。
    ``None`` なら全部の枝を、既定の枝を先にして返す。渡した引数だけでは決まらない枝も残す。

Returns
-------
dict
    ``latex``(式。条件や断りがあれば、すぐ下の行に書く。窓・LaTeX・報告書のどこへ渡しても付いて行く)、``formula``(式だけ)、
    ``when``(成り立つ条件。いつでも成り立つなら空の字)、``note``(断り。無ければ空の字)、
    ``symbols``(記号 -> ``{"is", "unit", "plain", "means"}``: 引数か返り値の名前、その単位、字だけの記号、``is`` に出てくる言葉の説明)、
    ``packages``(要る package)、``textbook``(op の計算が教科書の式と違う時だけ、教科書の形。同じなら空の字)、``textbook_symbols``(その形だけに出る記号)、
    ``more``(同じ op のほかの答えの式と、ほかの引数での式。``latex`` から ``packages`` までの表の並び。無ければ空)。

Examples
--------
>>> import formula
>>> formula.op_formula("beer_lambert_transmittance")["latex"]
'T = e^{- \\sigma L}'
>>> formula.op_formula("photon_uncertainty", {"relative": True})["formula"]
'u = \\frac{1}{\\sqrt{\\max ( n, n_{0} )}}'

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

## 型が繋がる次の op(`table` を入力に取れる)

[formula_values](formula_values.md) · [result_latex](result_latex.md)

## 同カテゴリ(`formula`)

[formula_image](formula_image.md) · [formula_svg](formula_svg.md) · [formula_mathml](formula_mathml.md) · [formula_values](formula_values.md) · [annotate_formula_layout](annotate_formula_layout.md) · [annotate_formula](annotate_formula.md) · [result_latex](result_latex.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
