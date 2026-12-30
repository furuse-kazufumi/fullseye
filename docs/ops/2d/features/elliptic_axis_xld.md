---
op: elliptic_axis_xld
dim: 2d
category: features
in: contour
out: match
halcon: elliptic_axis_xld
gpu: なし
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# elliptic_axis_xld — 2D `features` op

- **データ種**: `contour` → `match`
- **呼び出し**: `fullseye.apply(img, "elliptic_axis_xld", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `elliptic_axis_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![elliptic_axis_xld: input → output](../../_fig/elliptic_axis_xld.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![elliptic_axis_xld: stages](../../_fig/elliptic_axis_xld.chain.jpg)

## 使い方

最大の点数を持つ輪郭に楕円を当てはめ(``cv2.fitEllipse``)、``(Ra, Rb, Phi)`` を ``match`` データ種の 3 成分ベクトルで返す —— ``Ra``/``Rb`` は長半径・短半径 [px]、``Phi`` は主軸の角(ラジアン、列軸から**画面上で反時計回り**・行は下向き、-π/2 より大きく π/2 以下)。HALCON の ``elliptic_axis_xld``（Parameters of the equivalent ellipse of contours or polygons.）と同じ 3 値。

両軸が等しいか近いと、輪郭点の刻みや丸めで Phi が変わる。

★2026-11-03 まで Phi の**符号が逆**だった(``cv2.fitEllipse`` の角は画面上で時計回り。反時計回り 20 度の棒で -0.3505 rad)。

領域版 ``elliptic_axis`` と同じ形。輪郭点への最小二乗当てはめなので、領域の
モーメントからの値とは一致しない(30x70 の矩形で region (40.41, 17.31, 0.0) 対
xld (44.53, 16.99, 0.0018))。

★2026-09-26 まで短軸/長軸の比 1 スカラーを返していた
(``docs/hardening/dimensional-features-were-normalised.md``)。

``a``, ``b`` は未使用。点が 5 個以上の輪郭が無いときは 0(スカラー)を返す。
当てはめは**頂点**に対して行う(辺の途中は見ない)ので、直線の辺は途中にも点を置くこと。異なる点が
5 個未満の輪郭(4 隅だけの矩形など)では楕円が決まらないので、囲む面積のモーメント(HALCON の定義)から
求める: 半辺長 l1 の矩形で Ra = 2 l1 / sqrt(3)。
cv2 が要る。

空または点数不足なら知らせを出し、従来の代替値を返す。 An empty contour or too few points triggers a warning and returns the legacy placeholder. 一直線上の点は ValueError。 Collinear points raise ValueError. 円や正方形の輪郭には主軸が無く、角度は頂点の並びだけで決まる。二つの半径が近い時は角度を使わない。 The outline of a disc or a square has no main axis: its angle comes from the order and position of the vertices alone. Do not use the angle when the two radii are nearly equal.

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
elliptic_axis_xld 0.50 0.50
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
