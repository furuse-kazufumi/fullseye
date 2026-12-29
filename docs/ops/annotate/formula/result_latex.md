---
op: result_latex
dim: annotate
category: formula
in: table
out: table
gpu: なし
examples: [measured_formula_report]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# result_latex — ANNOTATE `formula` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.result_latex(value, kind=None, digits=4, names=('x', 'y'), errors=None, columns=None, units=None)` (実装を直接呼ぶなら `import formula; formula.result_latex(value, kind=None, digits=4, names=('x', 'y'), errors=None, columns=None, units=None)`、台帳から引くなら `opsannotate.get("result_latex")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

ほかの op の結果を LaTeX の文字列にする。当てはめた線・円・平面・多項式は式に、行列と姿勢は行列に、特徴量は表(tabular)に。

Parameters
----------
value : dict, tuple, list or array
    結果そのもの。:func:`measure.fit_line` と :func:`measure.fit_circle` の dict、:func:`match3d.fit_plane_3d` の組、``numpy.polyfit`` の係数
    (次数の高い方から)、2 次元の行列、:func:`camera.solve_pnp` の ``(R, t, 誤差)``、``apply_metrology_model`` の並び、``blob_features`` の dict。
kind : str or None
    ``line`` ``circle`` ``plane`` ``polynomial`` ``matrix`` ``pose`` ``metrology`` ``table``。None なら形から決める(1 次元の係数は決められないので断る)。
digits : int
    有効数字の桁数(1 から 15)。
names : (str, str)
    横と縦の記号。x は列、y は行(下向き)。
errors : sequence or None
    多項式の係数の誤差(係数と同じ並び)。渡した時だけ ``±`` が付く。
columns, units : sequence, dict
    表に入れる列の名前と、列ごとの単位。表のほかでは使えない。

Returns
-------
dict
    ``latex``、``kind``、``packages``(要る package。表は LaTeX だけで足りるので空)、``notes``(数を丸めた時の知らせ)。

Notes
-----
行列と表は列ごとに小数点以下の桁をそろえる。行列で、その列の最大の 1e-13 倍より小さい要素は計算の丸め屑とみなし 0 と書く。
表の字(列の名前、文字の列)は全部逃がすので、``\`` や ``%`` が入っていても命令として働かない。

Examples
--------
>>> import formula
>>> formula.result_latex({"cy": 11.0, "cx": 5.0, "dy": 0.8, "dx": 1.6, "rms": 0.0})["latex"]
'y = 0.5 x + 8.5'
>>> formula.result_latex([1.5, 0, -2.25], kind="polynomial")["latex"]
'y = 1.5 x^{2} - 2.25'
>>> print(formula.result_latex({"label": [1, 2], "area": [812.4, 97.25]}, units={"area": "px^2"})["latex"])
\begin{tabular}{rr}
\hline
label & area [$\mathrm{px}^{2}$] \\
\hline
$1$ & $812.40$ \\
$2$ & $97.25$ \\
\hline
\end{tabular}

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

[formula_values](formula_values.md)

## 同カテゴリ(`formula`)

[formula_image](formula_image.md) · [formula_svg](formula_svg.md) · [formula_mathml](formula_mathml.md) · [op_formula](op_formula.md) · [formula_values](formula_values.md) · [annotate_formula_layout](annotate_formula_layout.md) · [annotate_formula](annotate_formula.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
