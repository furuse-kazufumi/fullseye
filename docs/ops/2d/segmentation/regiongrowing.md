---
op: regiongrowing
dim: 2d
category: segmentation
in: image
out: region
halcon: regiongrowing
gpu: なし
examples: [gallery2d_segmentation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# regiongrowing — 2D `segmentation` op

- ここに統合: [`regiongrowing_mean`](regiongrowing_mean.md)（1.4.5 以降）。

- **データ種**: `image` → `region`
- **呼び出し**: `fullseye.apply(img, "regiongrowing", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `regiongrowing`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![regiongrowing: input → output](../../_fig/regiongrowing.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![regiongrowing: knob a sweep](../../_fig/regiongrowing.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![regiongrowing: knob b sweep](../../_fig/regiongrowing.b.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![regiongrowing: other inputs](../../_fig/regiongrowing.inputs.jpg)

*カラー (H,W,3) の入力は載せていない: この op は色チャネルを 3 本目の空間軸として扱う(色を跨ぐ)ため。チャネルごとに分けて呼ぶこと。*

## 使い方

領域成長の簡易近似。まず高いしきい値(``x > 0.5+0.3*a``)でシード
(種)領域を作り、それを ``1+4*b`` 回だけ二値膨張して広げる ―― 真の領域成長
(隣接画素との類似度を逐次判定しながら広げる)ではなく、しきい値+膨張という
軽量な代用になっている(近似の限界)。HALCON の ``regiongrowing``
（Segment an image using region growing.）の代役。

``a`` がシードのしきい値を、``b`` が膨張の反復回数を振る。両方が使われる。

**一様な画像(実測)**: 既定のつまみでの入力輝度 → 全画素の値(0 は背景、1 は前景)は `0–0.65` → `0`, `0.66–1` → `1`。測定寸法は 24×24, 64×80、輝度の刻みは 0.01。

## 詳しい使い方ガイド

- [gallery2d_segmentation ファミリ ガイド](../guides/gallery2d_segmentation.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
regiongrowing 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_segmentation](../../../../examples/gallery2d_segmentation.py) — `py -3.11 examples/gallery2d_segmentation.py`

## 型が繋がる次の op(`region` を入力に取れる)

[identity](../misc/identity.md) · [reg_erode](../region/reg_erode.md) · [reg_dilate](../region/reg_dilate.md) · [reg_open](../region/reg_open.md) · [reg_close](../region/reg_close.md) · [fill_holes](../region/fill_holes.md) · [select_largest](../region/select_largest.md) · [remove_small](../region/remove_small.md)

## 同カテゴリ(`segmentation`)

[threshold](threshold.md) · [ptile_threshold](ptile_threshold.md) · [sigma_threshold](sigma_threshold.md) · [otsu](otsu.md) · [canny](canny.md) · [adaptive_gauss_thresh](adaptive_gauss_thresh.md) · [sk_otsu](sk_otsu.md) · [sk_li](sk_li.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
