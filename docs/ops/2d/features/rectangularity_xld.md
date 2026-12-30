---
op: rectangularity_xld
dim: 2d
category: features
in: contour
out: feature
halcon: rectangularity_xld
gpu: なし
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# rectangularity_xld — 2D `features` op

- **データ種**: `contour` → `feature`
- **呼び出し**: `fullseye.apply(img, "rectangularity_xld", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `rectangularity_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![rectangularity_xld: input → output](../../_fig/rectangularity_xld.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![rectangularity_xld: stages](../../_fig/rectangularity_xld.chain.jpg)

## 使い方

矩形度の輪郭版。輪郭を塗りつぶして、**同じ 1 次・2 次モーメントを持つ矩形**との
差の面積をその矩形の面積で正規化する。矩形なら 1。HALCON の
``rectangularity_xld``（Shape factor for the rectangularity of contours or
polygons.）**と同じ定義**。

OpenCV 導入時は従来の輪郭ラスタ化、無い場合は画素中心の偶奇判定で塗る。どちらも領域版のモーメント矩形と比較する。細い形やサブピクセル境界では画素化の差が出る。a、b は未使用。

塗った画素中心の一部がモーメント矩形から外れるか、輪郭の幅が約 3 画素未満なら、どちらの経路も警告する。単純多角形の連続形状を測るには、多角形の面積を最小面積外接矩形の面積で割る。

自己交差でも Fullseye は偶奇塗りを評価し、符号付き面積が相殺する輪郭の内側を含める。一直線の輪郭は 0 を返す。 極端に小さい、または大きい座標・寸法ではアンダーフローやオーバーフローがあり得る。 NaN・無限大は通常拒否する。allow_nonfinite 指定時も Fullseye は有限値を要求する。OpenCV 側の結果は処理系に依存する。

比較した 732 件で両経路の差は最大 1。一直線の輪郭で、Fullseye は 0、OpenCV は 1 を返した。厳密な画素中心の塗りと独立したモーメント矩形を基準にすると、最大誤差は Fullseye が 0.05715、OpenCV が 1 で、Fullseye が基準に近かった。 / Across 732 comparisons the largest gap was 1, which is also the absolute bound. On a collinear contour, Fullseye gave 0 and OpenCV gave 1. Fullseye was closer to the exact pixel-centre fill scored against an independent moment rectangle. The maximum errors were 0.05715 for Fullseye and 1 for OpenCV.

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
rectangularity_xld 0.50 0.50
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
