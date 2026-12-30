---
op: xg_height_width_ratio
dim: 2d
category: xldgeom
in: contour
out: feature
halcon: height_width_ratio_xld
gpu: なし
examples: [gallery2d_geometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# xg_height_width_ratio — 2D `xldgeom` op

- **データ種**: `contour` → `feature`
- **呼び出し**: `fullseye.apply(img, "xg_height_width_ratio", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `height_width_ratio_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![xg_height_width_ratio: input → output](../../_fig/xg_height_width_ratio.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![xg_height_width_ratio: stages](../../_fig/xg_height_width_ratio.chain.jpg)

## 使い方

Axis-aligned bounding-box height/width ratio of the point set.

全輪郭の点(閉輪郭の重複終点は除く)をまとめ、行方向の広がり
``h = max(row) - min(row)`` と列方向の広がり ``w = max(col) - min(col)`` の比
``h / w`` を返す。``a``, ``b`` は未使用。

返り値は ``numpy.float64``。点が無ければ 0.0。``w`` が座標の大きさの 1e-12 倍以下
(全点が同じ列=縦一直線)では ``h`` がそれより大きければ 1e6、そうでなければ 0.0。
上限は 1e6。
軸並行の bbox なので回転に不変ではない(45° 傾いた細長い輪郭は 1 に近づく)。
回転不変な細長さは ``xg_elliptic_axis`` / ``xg_eccentricity`` を使う。
``h``, ``w`` は点座標の範囲(画素中心間の距離)で、画素数ベースの幅より 1 小さい。
複数輪郭があれば全体を囲む 1 つの bbox の比になる。
点がないか幅が測れなければ知らせを出す。 / An empty point set or unmeasurable width triggers a warning.

**同じ語幹の別の op**: `height_width_ratio` は入出力の型が違う別の処理で、名前が似ているだけ(`docs/IMPL_DIFFERENTIAL.md`)。

## 詳しい使い方ガイド

- [gallery2d_geometry ファミリ ガイド](../guides/gallery2d_geometry.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
threshold 0.50 0.50
sk_find_contours 0.50 0.50
xg_height_width_ratio 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_geometry](../../../../examples/gallery2d_geometry.py) — `py -3.11 examples/gallery2d_geometry.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`xldgeom`)

[xg_moments](xg_moments.md) · [xg_area_center](xg_area_center.md) · [xg_eccentricity](xg_eccentricity.md) · [xg_orientation](xg_orientation.md) · [xg_elliptic_axis](xg_elliptic_axis.md) · [xg_regress_contours](xg_regress_contours.md) · [xg_clip_contours](xg_clip_contours.md) · [xg_gen_polygons](xg_gen_polygons.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
