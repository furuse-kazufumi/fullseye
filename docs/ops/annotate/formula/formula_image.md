---
op: formula_image
dim: annotate
category: formula
in: text
out: rgba
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# formula_image — ANNOTATE `formula` op

- **データ種**: `text` → `rgba`
- **呼び出し**: `import fullseye as fs; fs.ledger.formula_image(latex, font_size=32, color=(0.0, 0.0, 0.0), background=None, pad=4, font_path=None)` (実装を直接呼ぶなら `import formula; formula.formula_image(latex, font_size=32, color=(0.0, 0.0, 0.0), background=None, pad=4, font_path=None)`、台帳から引くなら `opsannotate.get("formula_image")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

数式(LaTeX の文字列)を、地が透明な絵(rgba)にする。TeX も書体の導入も要らない。

Parameters
----------
latex : str
    式。LaTeX の書き方の部分集合(モジュールの説明の一覧)。``$`` は付けない。
font_size : float
    字の大きさ(em、画素)。1 から 2000。
color : str or sequence
    字の色。:mod:`annotate` と同じ役割名(``"emphasis"`` など)か、0 から 1 の RGB。
background : str or sequence or None
    背景の色。None なら透ける。
pad : float
    まわりの空き(画素)。
font_path : str or None
    組み込みの字に無い字(日本語など)に使う書体のファイル。None なら手元の書体を探す。

Returns
-------
(H, W, 4) float64
    RGB と不透明度、0 から 1。RGB は不透明度を掛けていない値。画素の不透明度は、字の線がその画素を覆う面積の割合。

Raises
------
FormulaError
    読めない式(場所と近い候補を言う)、書体に無い字、4,000 万画素を超える絵。

Examples
--------
>>> import formula
>>> rgba = formula.formula_image(r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}", font_size=40)
>>> rgba.shape[2], float(rgba[0, 0, 3]), float(rgba[..., 3].max())
(4, 0.0, 1.0)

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

## 型が繋がる次の op(`rgba` を入力に取れる)

—

## 同カテゴリ(`formula`)

[formula_svg](formula_svg.md) · [formula_mathml](formula_mathml.md) · [op_formula](op_formula.md) · [formula_values](formula_values.md) · [annotate_formula_layout](annotate_formula_layout.md) · [annotate_formula](annotate_formula.md) · [result_latex](result_latex.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
