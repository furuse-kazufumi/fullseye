---
op: circularity_xld
dim: 2d
category: features
in: contour
out: feature
halcon: circularity_xld
gpu: なし
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# circularity_xld — 2D `features` op

- **データ種**: `contour` → `feature`
- **呼び出し**: `fullseye.apply(img, "circularity_xld", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `circularity_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![circularity_xld: input → output](../../_fig/circularity_xld.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![circularity_xld: stages](../../_fig/circularity_xld.chain.jpg)

## 使い方

最大の輪郭について、シューレース公式の面積 ``F`` と、**囲まれた面積の重心**から
輪郭点までの最大距離 ``max`` から ``min(1, F/(π・max²))`` を計算する
(領域版 ``circularity`` の輪郭版)。HALCON の ``circularity_xld``
（Shape factor for the circularity (similarity to a circle) of contours or
polygons.）**と同じ式**。

★2026-09-26 まで等周比 ``4π・面積/周囲長²`` という別の量だった。重心は点の
平均ではなく面積の重心を使う —— 点が密な側に寄ってしまうため。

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
circularity_xld 0.50 0.50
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
