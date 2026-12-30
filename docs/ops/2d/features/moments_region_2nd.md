---
op: moments_region_2nd
dim: 2d
category: features
in: region
out: feature
halcon: moments_region_2nd
gpu: あり(lbl_moments_region_2nd)
examples: [gallery2d_features, scale_law_of_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# moments_region_2nd — 2D `features` op

- `moments_region_2nd` の互換別名は `moments_region_2nd_invar`。

- **データ種**: `region` → `feature`
- **呼び出し**: `fullseye.apply(img, "moments_region_2nd", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `moments_region_2nd`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: あり(`lbl_moments_region_2nd`、`device="cuda"` で高速経路)

![moments_region_2nd: input → output](../../_fig/moments_region_2nd.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![moments_region_2nd: stages](../../_fig/moments_region_2nd.chain.jpg)

## 使い方

正規化中心 2 次モーメントの和の絶対値 ``|μ20 + μ02|``(``skimage.
measure.moments_normalized`` 由来)。HALCON の ``moments_region_2nd``
（Calculate the geometric moments of regions.）は本来 M20/M02/M11 を
それぞれ返すが、この代役では 1 スカラーに単純化するため 2 成分を単純
加算した合成値で近似している(個々の方向成分は失われる)。

★2026-09-26 まで ``min(1, ...)`` で頭打ちしていた —— 細長い形(幅 4・長さ 80 以上)で**全部 1.0** になり、形が違うのに同じ数が返っていた。値域 [0,1] は feature の契約ではない(``docs/hardening/features-saturated-at-one.md``)。

★**``moments_region_2nd_invar`` はこの op の互換別名で、同じ数を返す。** ``|μ20+μ02|`` は定義上 Hu の第 1 不変モーメントそのものなので、別の量ではない。別名は 2.0 以降も使える。HALCON では前者が 5 値、後者が 3 値の別演算子である。docs/KNOWN_ISSUES.md §52。

``a``, ``b`` は未使用。

空の領域では知らせを出し、従来の代替値を返す。 An empty region triggers a warning and returns the legacy placeholder.

$$\eta = \frac{\mu_{20} + \mu_{02}}{A^{2}}$$

v の中で一番大きいひと続きの塊についての値

η = `return` · μ_20 = `central_moment(v, 2, 0)` [px^4] · μ_02 = `central_moment(v, 0, 2)` [px^4] · A = `area(v)` [px^2]

- `central_moment`: 画素ごとの (行 - 行の平均)^p (列 - 列の平均)^q の和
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
moments_region_2nd 0.50 0.50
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
