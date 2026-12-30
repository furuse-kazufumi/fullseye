---
op: compactness_xld
dim: 2d
category: features
in: contour
out: feature
halcon: compactness_xld
gpu: なし
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# compactness_xld — 2D `features` op

- **データ種**: `contour` → `feature`
- **呼び出し**: `fullseye.apply(img, "compactness_xld", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `compactness_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![compactness_xld: input → output](../../_fig/compactness_xld.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![compactness_xld: stages](../../_fig/compactness_xld.chain.jpg)

## 使い方

最大の輪郭についてコンパクトさ ``max(1, 周囲長²/(4π・面積))`` を計算する
(``compactness`` の輪郭版)。円で 1、細長い/ぎざぎざなほど大きく、**上限は無い**。
HALCON の ``compactness_xld``（Shape factor for the compactness of contours
or polygons.）**と同じ式**。

**周囲長の規約:** ここではトレース済み XLD の隣接点どうしのユークリッド弧長を
足す。領域版 ``compactness`` / ``contlength`` が使う ``skimage.measure.perimeter``
とは別の推定量であり、同じ形でも絶対値を直接比べない。region の
``perimeter`` と ``perimeter_crofton`` の実測バイアス表は ``compactness`` /
``contlength`` の説明と ``docs/KNOWN_ISSUES.md`` §50 を参照。

★2026-09-26 まで ``/10`` して 1 で頭打ちしていた —— **領域版と同じ欠陥が輪郭版
にも在った**。直した op の双子を見落とすと穴が半分残る
(``docs/hardening/compactness-saturated-at-one.md``)。

``a``, ``b`` は未使用。

空または点数不足なら従来の代替値を返す。 An empty contour or too few points returns the legacy placeholder. OpenCV が無い環境では代替値に知らせを添える。 Without OpenCV, the placeholder comes with a warning. OpenCV が無い環境では面積ゼロの場合も知らせを出す。 Without OpenCV, zero enclosed area also triggers a warning.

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
sk_find_contours 0.50 0.50
compactness_xld 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
