---
op: edges_sub_pix
dim: 2d
category: contour
in: image
out: contour
halcon: edges_sub_pix
gpu: あり(許可リスト)
examples: [colour_subpixel_edge, gallery2d_contour_measure, quickstart]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# edges_sub_pix — 2D `contour` op

- **データ種**: `image` → `contour`
- **呼び出し**: `fullseye.apply(img, "edges_sub_pix", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `edges_sub_pix`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

![edges_sub_pix: input → output](../../_fig/edges_sub_pix.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![edges_sub_pix: knob a sweep](../../_fig/edges_sub_pix.a.jpg)

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![edges_sub_pix: other inputs](../../_fig/edges_sub_pix.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

サブピクセル精度のエッジ輪郭抽出。勾配とその法線方向(``gradient_
normals``)を求め、非極大抑制(Canny と同じ、法線方向の両隣より強い画素だけ)で
1 画素幅に細らせ、しきい値(``0.15+0.5*a``、最大勾配で正規化した強度)を超える画素を
**曲線に沿って並べた輪郭**に繋ぎ(分岐点で別の輪郭に分ける。閉じたエッジは始点で閉じる)、
放物線当てはめで各点を法線方向にサブピクセル位置へ精密化する(``subpixel_
refine_edges``、``ops`` 側の同名 op と共有する実装 ―― 2026-09-02 修正で
真の意味でサブピクセルになった。旧実装は整数画素座標をそのまま返して
いた)。HALCON の ``edges_sub_pix``（Extract sub-pixel precise edges using
Deriche, Lanser, Shen, or Canny filters.）に相当。

点は輪郭ごとに**曲線に沿った順**(隣り合う点の距離は約 1 px)なので、``length_xld`` は
エッジの長さ、``area_center_xld`` / ``circularity_xld`` は閉じたエッジの囲む形を測れる
(r = 18 px の円板で length_xld 約 113 px = 2πr)。

★2026-11-03 まで、しきい値を超えた幅 2〜3 px の**帯**の画素を**ラスタ順**のまま 1 輪郭に
していた —— 同じ円板で length_xld が 2508 px(点の並びが行ごとに往復していた)。
点の向きに依らない量(直線当てはめ ``fit_line_contour_xld`` など)は以前と同じ値に近い。

``a`` がエッジ強度のしきい値を振る。``b`` は未使用。

画像全体の輝度勾配が一定なら空の輪郭を返す。非線形の滑らかな勾配は検出されることがある。 / A globally affine intensity field returns no contours. Smooth nonlinear gradients can still produce detections.

どちらを使うか: 物の形をたどる時や模様のある写真はこの op。飽和していない段差の位置を、点ごとの標準誤差つきで
求める時は ``edges_sub_pix_step``(時間は長くかかる)。

Raises:
    FsValueError: NaN / inf を含む画像。

## 詳しい使い方ガイド

- [gallery2d_contour_measure ファミリ ガイド](../guides/gallery2d_contour_measure.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
edges_sub_pix 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [colour_subpixel_edge](../../../../examples/colour_subpixel_edge.py) — `py -3.11 examples/colour_subpixel_edge.py`
- [gallery2d_contour_measure](../../../../examples/gallery2d_contour_measure.py) — `py -3.11 examples/gallery2d_contour_measure.py`
- [quickstart](../../../../examples/quickstart.py) — `py -3.11 examples/quickstart.py`

## 型が繋がる次の op(`contour` を入力に取れる)

[identity](../misc/identity.md) · [select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [count_contours](../features/count_contours.md) · [total_length](../features/total_length.md) · [select_contours_xld](select_contours_xld.md)

## 同カテゴリ(`contour`)

[select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [sk_find_contours](sk_find_contours.md) · [lines_gauss](lines_gauss.md) · [select_contours_xld](select_contours_xld.md) · [smooth_contours_xld](smooth_contours_xld.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
