---
op: threshold_sub_pix
dim: 2d
category: contour
in: image
out: contour
halcon: threshold_sub_pix
gpu: なし
examples: [duct_flow_wear, fit_circle_xld_bore, gallery2d_contour_measure, good_shape_from_pictures, mcp_task_score, poc_peg_insertion_tactile, poc_screw_thread_metrology, select_contours_and_lines]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# threshold_sub_pix — 2D `contour` op

- ここに統合: [`sk_find_contours`](sk_find_contours.md)（1.4.5 以降）。

- **データ種**: `image` → `contour`
- **呼び出し**: `fullseye.apply(img, "threshold_sub_pix", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `threshold_sub_pix`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![threshold_sub_pix: input → output](../../_fig/threshold_sub_pix.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![threshold_sub_pix: knob a sweep](../../_fig/threshold_sub_pix.a.jpg)

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![threshold_sub_pix: other inputs](../../_fig/threshold_sub_pix.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

マーチングスクエア法(``skimage.measure.find_contours``)によるレベル
クロッシング(等高線)抽出。指定した階調レベル(``0.2+0.5*a``)を横切る位置を
サブピクセル精度で輪郭として返す。HALCON の ``threshold_sub_pix``
（Extract level crossings from an image with subpixel accuracy.）に相当。

``a`` がクロッシングを取るレベルを振る。``b`` は未使用。scikit-image が無い環境では ``MissingDependencyError``(何を入れればよいかを言う)で止まる —— 別の答えは返さない。

## 詳しい使い方ガイド

- [gallery2d_contour_measure ファミリ ガイド](../guides/gallery2d_contour_measure.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
threshold_sub_pix 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [duct_flow_wear](../../../../examples/duct_flow_wear.py) — `py -3.11 examples/duct_flow_wear.py`
- [fit_circle_xld_bore](../../../../examples/fit_circle_xld_bore.py) — `py -3.11 examples/fit_circle_xld_bore.py`
- [gallery2d_contour_measure](../../../../examples/gallery2d_contour_measure.py) — `py -3.11 examples/gallery2d_contour_measure.py`
- [good_shape_from_pictures](../../../../examples/good_shape_from_pictures.py) — `py -3.11 examples/good_shape_from_pictures.py`
- [mcp_task_score](../../../../examples/mcp_task_score.py) — `py -3.11 examples/mcp_task_score.py`
- [poc_peg_insertion_tactile](../../../../examples/poc_peg_insertion_tactile.py) — `py -3.11 examples/poc_peg_insertion_tactile.py`
- [poc_screw_thread_metrology](../../../../examples/poc_screw_thread_metrology.py) — `py -3.11 examples/poc_screw_thread_metrology.py`
- [select_contours_and_lines](../../../../examples/select_contours_and_lines.py) — `py -3.11 examples/select_contours_and_lines.py`

## 型が繋がる次の op(`contour` を入力に取れる)

[identity](../misc/identity.md) · [select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [count_contours](../features/count_contours.md) · [total_length](../features/total_length.md) · [select_contours_xld](select_contours_xld.md)

## 同カテゴリ(`contour`)

[select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [sk_find_contours](sk_find_contours.md) · [edges_sub_pix](edges_sub_pix.md) · [lines_gauss](lines_gauss.md) · [select_contours_xld](select_contours_xld.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
