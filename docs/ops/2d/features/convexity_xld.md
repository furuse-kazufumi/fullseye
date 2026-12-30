---
op: convexity_xld
dim: 2d
category: features
in: contour
out: feature
halcon: convexity_xld
gpu: なし
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# convexity_xld — 2D `features` op

- **データ種**: `contour` → `feature`
- **呼び出し**: `fullseye.apply(img, "convexity_xld", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `convexity_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![convexity_xld: input → output](../../_fig/convexity_xld.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![convexity_xld: stages](../../_fig/convexity_xld.chain.jpg)

## 使い方

最も点数の多い輪郭の面積を凸包の面積で割る。 / Divide the area of the contour with the most points by its convex hull area.

OpenCV が無い場合は倍精度の凸包と靴紐公式を使う。両経路とも凸包面積の下限は 1e-6 px²。a、b は未使用。点が 3 個未満、または囲む面積がゼロの場合は警告して 0 を返す。

解析 L 字では OpenCV、Fullseye ともに凸性 0.75 を厳密に返した。 / Both OpenCV and Fullseye returned the exact convexity of 0.75 on the analytic L shape.

OpenCV の凸包は単精度で計算され、細い輪郭などでは凸性が変わる。比較した 205 件で両経路の差は最大 0.01044。厳密な多角形面積比との差は Fullseye が最大 1.42e-10、OpenCV が最大 0.01044 で、Fullseye が真値に近かった。いずれの出力も [0,1] に収まり、一般の差の上限は 1。 / OpenCV uses a single-precision hull, which can change the score for thin contours. Across 205 comparisons the difference was at most 0.01044. Against exact polygon area ratios the maximum errors were 1.42e-10 for Fullseye and 0.01044 for OpenCV, so Fullseye was closer. The general absolute bound is 1 since both scores lie in [0,1].

空または点数不足なら知らせを出し、従来の代替値を返す。 An empty contour or too few points triggers a warning and returns the legacy placeholder. 面積ゼロの場合も知らせを出す。 Zero enclosed area also triggers a warning.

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
convexity_xld 0.50 0.50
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
