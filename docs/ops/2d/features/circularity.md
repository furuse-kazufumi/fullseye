---
op: circularity
dim: 2d
category: features
in: region
out: feature
halcon: circularity
gpu: 鎖の中だけ(lbl_circularity)
examples: [gallery2d_features, measured_formula_report, poc_cell_counting, poc_particle_sizing, poc_rotation_invariance_audit, select_contours_and_lines, shape_factors_closed_form]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# circularity — 2D `features` op

- **データ種**: `region` → `feature`
- **呼び出し**: `fullseye.apply(img, "circularity", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `circularity`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: 鎖の中だけ(`lbl_circularity`)。隣の段も GPU のパイプラインでは GPU に載せたまま走る。単独の呼び出しは `device="cuda"` でも CPU(単独では CPU に勝たないと実測した)

![circularity: input → output](../../_fig/circularity.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![circularity: stages](../../_fig/circularity.chain.jpg)

## 使い方

円形度 ``min(1, 面積 /(π・max²))``。``max`` は**重心から輪郭画素までの最大距離**
で、円なら 1、細長い形や大きな出っ張り・穴があるほど小さい。連結成分が複数ある
場合は最大面積のものだけを評価する。HALCON の ``circularity``（Shape factor for
the circularity (similarity to a circle) of a region.）**と同じ式**。

★2026-09-26 まで等周比 ``4π・面積/周囲長²`` という**別の量**を返していた。
名前は HALCON から借りているのに数が違うので、HALCON のレシピを移してきた人が
同じしきい値で違う判定を得ていた(正方形で 0.826 対 0.670 と**順序まで変わる**)。
``docs/hardening/halcon-named-shape-factors.md``。

``a``, ``b`` は未使用。

空の領域では知らせを出し、従来の代替値を返す。 An empty region triggers a warning and returns the legacy placeholder.

$$C = \min \left( 1 , \frac{A}{\pi d^{2}} \right)$$

v の中で一番大きいひと続きの塊についての値

C = `return` · A = `area(v)` [px^2] · d = `farthest(v)` [px]

教科書の形(この op の計算とは違う):

$$C = \frac{4 \pi A}{P^{2}}$$

P = `perimeter(v)` [px]

- `area`: 一番大きい塊の画素の数
- `farthest`: 重心から一番遠い縁の画素までの距離
- `perimeter`: その輪郭の長さ

## 詳しい使い方ガイド

- [gallery2d_features ファミリ ガイド](../guides/gallery2d_features.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
threshold 0.50 0.50
circularity 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`
- [measured_formula_report](../../../../examples/measured_formula_report.py) — `py -3.11 examples/measured_formula_report.py`
- [poc_cell_counting](../../../../examples/poc_cell_counting.py) — `py -3.11 examples/poc_cell_counting.py`
- [poc_particle_sizing](../../../../examples/poc_particle_sizing.py) — `py -3.11 examples/poc_particle_sizing.py`
- [poc_rotation_invariance_audit](../../../../examples/poc_rotation_invariance_audit.py) — `py -3.11 examples/poc_rotation_invariance_audit.py`
- [select_contours_and_lines](../../../../examples/select_contours_and_lines.py) — `py -3.11 examples/select_contours_and_lines.py`
- [shape_factors_closed_form](../../../../examples/shape_factors_closed_form.py) — `py -3.11 examples/shape_factors_closed_form.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
