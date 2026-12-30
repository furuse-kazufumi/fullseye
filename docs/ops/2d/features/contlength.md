---
op: contlength
dim: 2d
category: features
in: region
out: feature
halcon: contlength
gpu: あり(lbl_contlength)
examples: [gallery2d_features, scale_law_of_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# contlength — 2D `features` op

- **データ種**: `region` → `feature`
- **呼び出し**: `fullseye.apply(img, "contlength", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `contlength`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: あり(`lbl_contlength`、`device="cuda"` で高速経路)

![contlength: input → output](../../_fig/contlength.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![contlength: stages](../../_fig/contlength.chain.jpg)

## 使い方

領域の周囲長 [px] (``regionprops`` の ``perimeter``)。HALCON の ``contlength``（Contour length of a region.）と同じ量・同じ単位。

**周囲長の規約(この op は太字の行を使う)。** 真の周囲長に対する実測比は次の
とおりで、値は推定量を替えると互換ではない。

| 推定量 | 円 r=96 / 真値 | 正方形 128 / 真値 | この op |
|---|---:|---:|---|
| **``skimage.measure.perimeter``** | **1.0518** | **0.9922** | **使用する** |
| ``skimage.measure.perimeter_crofton`` | 1.0016 | 0.9459 | 使用しない |

前者は曲線で +5.18 % の側へ、Crofton は軸平行で -5.41 % の側へ寄る。解像度を
上げても規約差は消えない。``docs/KNOWN_ISSUES.md`` §50。

★2026-09-26 まで画像の外周長 ``2*(H+W)`` で割って 1.0 で頭打ちにした値を返していた
(30x70 の矩形で 0.2450、いまは 196.0)。
``docs/hardening/dimensional-features-were-normalised.md``。

幅 1 画素の筋ではこの推定量は両側を別々に数えない。幅 2 画素の筋からの連続性や、細くするほど compactness が増えることは保証しない。 / For one-pixel-wide structures this estimator counts the two sides together. Compactness need not increase as the width drops to one pixel.

``a``, ``b`` は未使用。

空の領域では知らせを出し、従来の代替値を返す。 An empty region triggers a warning and returns the legacy placeholder.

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
contlength 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`
- [scale_law_of_features](../../../../examples/scale_law_of_features.py) — `py -3.11 examples/scale_law_of_features.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
