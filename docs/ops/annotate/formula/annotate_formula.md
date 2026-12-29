---
op: annotate_formula
dim: annotate
category: formula
in: image2d × text
out: image2d
gpu: なし
examples: [measured_formula_report]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# annotate_formula — ANNOTATE `formula` op

- **データ種**: `image2d × text` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.annotate_formula(img, latex, xy, anchor='lt', font_size=20, color='neutral', text_color=None, box_color=None, box_alpha=0.72, pad=6, border=0, border_color=None, outline=0, outline_color=None, font_path=None, scheme='okabe_ito', min_contrast=None, style=None)` (実装を直接呼ぶなら `import formula; formula.annotate_formula(img, latex, xy, anchor='lt', font_size=20, color='neutral', text_color=None, box_color=None, box_alpha=0.72, pad=6, border=0, border_color=None, outline=0, outline_color=None, font_path=None, scheme='okabe_ito', min_contrast=None, style=None)`、台帳から引くなら `opsannotate.get("annotate_formula")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像の上に数式を置く。引数の並びは :func:`annotate.annotate_table` と同じ(字の代わりに LaTeX)。

Parameters
----------
img : (H, W) or (H, W, C)
    画像。写しに描いて返す。
latex : str
    式(モジュールの説明の一覧)。値を入れた式は :func:`formula_values` の ``latex`` をそのまま渡せる。
xy : (x, y)
    置く場所(画素)。``anchor`` の 2 字が、矩形のどこをそこへ合わせるかを決める(``lt`` = 左上、``cm`` = 真ん中、``rb`` = 右下)。
font_size : float
    字の大きさ(em、画素)。
color : str or sequence
    板と枠の色の役割名。
text_color, box_color, border_color, outline_color
    字・板・枠・縁取りの色。None なら、字は板の上で読める方の明暗、縁取りは字と反対の明暗を選ぶ。
box_alpha : float
    板の濃さ。0 で板なし。
outline : float
    字の縁取りの太さ(画素、0 から 20)。板なしで写真の上に置く時に使う。
min_contrast : float or None
    字と地の明るさの比の下限。None なら :mod:`annotate` の既定。割ると例外(読めない式を黙って置かない)。

Raises
------
ValueError
    画像からはみ出す時、読めない明るさの時。

Examples
--------
>>> import numpy as np, formula
>>> out = formula.annotate_formula(np.zeros((80, 200)), r"C = \frac{4\pi A}{P^2}", (10, 10))
>>> out.shape, bool(out.max() > 0.9)
((80, 200), True)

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

## 型が繋がる次の op(`image2d` を入力に取れる)

[text_box](../text/text_box.md) · [arrow](../pointer/arrow.md) · [leader_line](../pointer/leader_line.md) · [label_points](../pointer/label_points.md) · [crosshair](../pointer/crosshair.md) · [legend_box](../furniture/legend_box.md) · [color_bar](../furniture/color_bar.md) · [scale_bar](../furniture/scale_bar.md)

## 同カテゴリ(`formula`)

[formula_image](formula_image.md) · [formula_svg](formula_svg.md) · [formula_mathml](formula_mathml.md) · [op_formula](op_formula.md) · [formula_values](formula_values.md) · [annotate_formula_layout](annotate_formula_layout.md) · [result_latex](result_latex.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
