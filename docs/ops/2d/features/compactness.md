---
op: compactness
dim: 2d
category: features
in: region
out: feature
halcon: compactness
gpu: 鎖の中だけ(lbl_compactness)
examples: [gallery2d_features, shape_factors_closed_form]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# compactness — 2D `features` op

- **データ種**: `region` → `feature`
- **呼び出し**: `fullseye.apply(img, "compactness", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `compactness`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: 鎖の中だけ(`lbl_compactness`)。隣の段も GPU のパイプラインでは GPU に載せたまま走る。単独の呼び出しは `device="cuda"` でも CPU(単独では CPU に勝たないと実測した)

![compactness: input → output](../../_fig/compactness.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![compactness: stages](../../_fig/compactness.chain.jpg)

## 使い方

コンパクトさ ``max(1, 周囲長² / (4π・面積))``。円で 1、細長い/ぎざぎざ/穴が多いほど
大きくなり、**上限は無い**。HALCON の ``compactness``（Shape factor for the
compactness of a region.）と同じ量。

**周囲長の規約(この op は太字の行を使う)。** 絶対値は境界の推定量に載る。

| 推定量 | 円 r=96 / 真値 | 正方形 128 / 真値 | この op |
|---|---:|---:|---|
| **``skimage.measure.perimeter``** | **1.0518** | **0.9922** | **使用する** |
| ``skimage.measure.perimeter_crofton`` | 1.0016 | 0.9459 | 使用しない |

したがって曲線では前者の偏りが解像度を上げても +5.18 % まで残り、Crofton へ
替えれば円には寄るが軸平行の正方形で -5.41 % になる。推定量を替えても数値は
互換ではない。``docs/KNOWN_ISSUES.md`` §50。

★2026-09-26 まで ``/10`` して ``min(1.0, ...)`` で切っていた —— 値を [0,1] に
収めるための便宜だったが、``周囲長²/(4π・面積)`` が 10 を超える形(幅 2 px なら
長さ 80 以上の傷)を**全部 1.0 に潰していた**。傷や割れという、いちばん見たい
領域で「形が違うのに同じ数」が返っていたことになる。値域 [0,1] はそもそも
feature の契約ではない(``elliptic_axis`` は 6.35、``r3_region_features`` は
18.1 を返す)ので、潰す理由が無かった ——
``docs/hardening/compactness-saturated-at-one.md``。

HALCON と同じく ``max(1, C)`` と**下で**切る(画素近似で 1 を下回りうるため。
HALCON 23.11 の ``compactness`` の説明: 「C = max(1, C′)」「The value of C is
clipped to 1.0」、返り値の表明 ``Compactness >= 1.0 || Compactness == 0``)。
半径 3〜6 の円板は 1.0 になる。領域が空なら 0。

★2026-11-05(敵対的検証 第 2 巡 P2)まで、この説明は「ここでは切らない」と
書いていた —— 実装は 2026-09-26 から HALCON の ``max(1, C)`` で、説明文だけが
その前の方針のまま残っていた。

幅 1 画素の筋ではこの推定量は両側を別々に数えない。幅 2 画素の筋からの連続性や、細くするほど compactness が増えることは保証しない。 / For one-pixel-wide structures this estimator counts the two sides together. Compactness need not increase as the width drops to one pixel.

``a``, ``b`` は未使用。

空の領域では知らせを出し、従来の代替値を返す。 An empty region triggers a warning and returns the legacy placeholder.

$$C = \max \left( 1 , \frac{P^{2}}{4 \pi A} \right)$$

v の中で一番大きいひと続きの塊についての値

C = `return` · P = `perimeter(v)` [px] · A = `area(v)` [px^2]

- `perimeter`: その輪郭の長さ
- `area`: 一番大きい塊の画素の数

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
compactness 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`
- [shape_factors_closed_form](../../../../examples/shape_factors_closed_form.py) — `py -3.11 examples/shape_factors_closed_form.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
