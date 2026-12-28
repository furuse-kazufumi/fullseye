---
op: cooc_feature_matrix
dim: 2d
category: texture
in: image
out: feature
halcon: cooc_feature_matrix
gpu: なし
examples: [gallery2d_texture_freq, poc_real_texture_invariance]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# cooc_feature_matrix — 2D `texture` op

- **データ種**: `image` → `feature`
- **呼び出し**: `fullseye.apply(img, "cooc_feature_matrix", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `cooc_feature_matrix`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![cooc_feature_matrix: input → output](../../_fig/cooc_feature_matrix.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![cooc_feature_matrix: knob a sweep](../../_fig/cooc_feature_matrix.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![cooc_feature_matrix: knob b sweep](../../_fig/cooc_feature_matrix.b.jpg)

## 使い方

グレーレベル共起行列(GLCM、``skimage.feature.graycomatrix``、16 階調
に量子化、距離 ``1+3*a``、角度 0°)から Haralick テクスチャ特徴量
``energy``(角二次モーメント Σ P²、行列の値の集中度=テクスチャの均一性)を計算
する。HALCON の ``cooc_feature_matrix``（Calculate gray value features
from a co-occurrence matrix.）に相当(HALCON は複数の特徴量・複数角度を
同時に返せるが、ここでは energy・角度 0° 固定に単純化)。

値は HALCON の Energy と同じ二乗和で、``skimage`` の ``graycoprops`` の ``energy``(この平方根)ではない。1.3.4 までは平方根を返していた。

``a`` が共起を取る画素間距離を 1〜4 の範囲で振る。★``b >= 0.75`` で **0/45/90/135 度の 4 方向を平均**する(既定 ``b=0.5`` は 0 度だけ)。

実写テクスチャ(brick / grass / gravel)を回して測ると(``poc_real_texture_invariance`` の節 6)、**効くかどうかは距離 ``a`` で変わる**:

* まず ``a`` を伸ばすと**素材どうしの分解能そのものが潰れる**(0.0119 -> 0.0033、3.7 分の 1)。異方な brick の振れ幅は分解能の **0.98 -> 12.78 倍**へ膨らむ。
* 4 方向平均は**等方な素材には短中距離で効く**(grass 0.21 -> 0.11、gravel 0.22 -> 0.12)。
* 異方な brick には**距離 4 ではっきり効き**(12.78 -> 6.18)、**距離 1 では逆に悪化する**(0.98 -> 1.90)。
* 距離 4 まで来ると等方な grass すら改善しない(0.16 -> 0.18)—— 分解能が潰れたあとは平均しても取り返せない。

**長い距離で使うときは、平均を掛ける前に素材がまだ分かれているかを確かめること。**なお「取り違えの回数」で測ると手順(補間の次数・切り出し方・角度の刻み)に敏感で、比(振れ幅 / 分解能)のほうが安定する。

## 詳しい使い方ガイド

- [gallery2d_texture_freq ファミリ ガイド](../guides/gallery2d_texture_freq.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
cooc_feature_matrix 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_texture_freq](../../../../examples/gallery2d_texture_freq.py) — `py -3.11 examples/gallery2d_texture_freq.py`
- [poc_real_texture_invariance](../../../../examples/poc_real_texture_invariance.py) — `py -3.11 examples/poc_real_texture_invariance.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`texture`)

[std_filter](std_filter.md) · [local_bimodality](local_bimodality.md) · [local_std](local_std.md) · [scale_select_std](scale_select_std.md) · [bootstrap_std_error](bootstrap_std_error.md) · [structure_tensor_orientation](structure_tensor_orientation.md) · [structure_tensor_coherence](structure_tensor_coherence.md) · [gabor](gabor.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
