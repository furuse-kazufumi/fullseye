---
op: area_center_xld
dim: 2d
category: features
in: contour
out: match
halcon: area_center_xld
gpu: なし
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# area_center_xld — 2D `features` op

- **データ種**: `contour` → `match`
- **呼び出し**: `fullseye.apply(img, "area_center_xld", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `area_center_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![area_center_xld: input → output](../../_fig/area_center_xld.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![area_center_xld: stages](../../_fig/area_center_xld.chain.jpg)

## 使い方

最大の点数を持つ輪郭 1 本が囲む多角形の面積と重心を ``(面積 [px²], 重心の行 [px], 重心の列 [px])`` の 3 成分ベクトルで返す。HALCON の ``area_center_xld``（Area and center of gravity (centroid) of contours and polygons.）の 4 値のうち、向きの印 PointOrder を除く 3 値。

面積はシューレース公式(靴紐公式)、重心は点の平均ではなく**囲まれた面積の重心**。
``match`` データ種の 1 次元ベクトルで返す(``area_center`` と同じ形)。

★2026-09-26 まで面積だけを画像の全画素数で割った 1 スカラーを返していた
(``docs/hardening/dimensional-features-were-normalised.md``)。

``a``, ``b`` は未使用。点が 3 個以上の輪郭が無いときは 0(スカラー)を返す。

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
area_center_xld 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`

## 型が繋がる次の op(`match` を入力に取れる)

[identity](../misc/identity.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
