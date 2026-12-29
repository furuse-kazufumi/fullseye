---
op: formula_values
dim: annotate
category: formula
in: text × table
out: table
gpu: なし
examples: [measured_formula_report]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# formula_values — ANNOTATE `formula` op

- **データ種**: `text × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.formula_values(latex, values, unit='', digits=4, answer=None, units=True)` (実装を直接呼ぶなら `import formula; formula.formula_values(latex, values, unit='', digits=4, answer=None, units=True)`、台帳から引くなら `opsannotate.get("formula_values")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

式に測った値を入れて、式・値を入れた式・答えの 3 段にする。

Parameters
----------
latex : str
    式。``C = \frac{4\pi A}{P^2}`` のように = は 1 つまで(無くてもよい)。
values : dict
    記号(LaTeX)-> 値。値は数、``(値, 誤差)``、または ``{"value", "error", "unit", "name", "from"}``。``from`` は
    どこで測ったかの覚え書き ``{"op": ..., "window": ..., "region": ...}``(数式の窓が出す)。誤差は標準不確かさ(1 σ)。
unit : str
    答えの単位(``"mm"`` ``"px^2"`` ``"m/s"`` ``"deg"`` ``"%"``)。値に単位があれば換算して計算し、次元の合わない式と知らない単位は断る。
    省くと、値の単位から決める。長さなどの単位がどの値にも無い時は、数だけで計算して書くだけ(角と ``%`` は数なので計算に入る)。
digits : int
    誤差の無い数を見せる桁数(有効数字、1 から 15)。
answer : float or (float, float) or None
    答えを外で計算した時の値(と誤差)。None なら式を計算する。総和や行列のように、ここで計算しない式には要る。
units : bool
    値を入れた式の中にも単位を書くか。False でも、単位を落とすと答えと合わなくなる式には書く(``notes`` で知らせる)。

Returns
-------
dict
    ``formula`` ``substituted`` ``answer``(それぞれ単独で使える LaTeX)、``latex``(3 段を = でそろえた 1 つの式)、
    ``text``(答えだけ、普通の字)、``value``(丸める前の答え)、``error``(無ければ None)、``unit``、
    ``symbols``(記号・名前・値・単位・出どころの表)、``packages``(LaTeX で要る package)、``notes``(丸めと誤差の扱いの説明)。

Raises
------
FormulaError
    値の無い記号、式に無い記号、1 つに読めない式(``a/b c``、底の無い ``\log``)、0 で割る式など。黙って推測しない。

Notes
-----
答えは丸める前の値から出す。見えている数で計算し直すと最後の桁がずれる事がある。``±`` は誤差を渡した時だけ付き、
答えの誤差は 1 次の伝播(記号どうしは独立)。誤差は 1 桁か 2 桁(Particle Data Group の決まり)、値は誤差と同じ位まで。
``|x|``・``\min``・``\max`` の折れ目が誤差の中にある時、誤差は上限の見積もりになる(``notes`` で知らせる)。``1\,000`` は 1000。
整数と小数は、根や関数や測った小数が入るまで丸めずに計算する。``{...}`` は描かれないので、``5{-3}`` は 2、``6/{1+2}`` は断る。

Examples
--------
>>> import formula
>>> r = formula.formula_values(r"C = \frac{4\pi A}{P^2}", {"A": (812.4, 1.5), "P": (103.7, 0.3)})
>>> r["text"], r["answer"]
('0.949 ± 0.006', 'C = 0.949 \\pm 0.006')
>>> formula.formula_values("d = 2r", {"r": {"value": 1.25, "unit": "mm"}}, unit="mm")["substituted"]
'd = 2 \\times 1.25 \\, \\mathrm{mm}'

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

[result_latex](result_latex.md)

## 同カテゴリ(`formula`)

[formula_image](formula_image.md) · [formula_svg](formula_svg.md) · [formula_mathml](formula_mathml.md) · [op_formula](op_formula.md) · [annotate_formula_layout](annotate_formula_layout.md) · [annotate_formula](annotate_formula.md) · [result_latex](result_latex.md)

---
*Provenance: formula.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
