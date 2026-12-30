---
op: polar_trans_image
dim: 2d
category: geometry
in: image
out: image
halcon: polar_trans_image
gpu: なし
examples: [gallery2d_geometry, poc_allsky_cloud_cover, poc_gear_tooth_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# polar_trans_image — 2D `geometry` op

- 2.0.0 では `polar_trans_image_ext` の処理が名前どおりになります。 現在の結果を得るには `polar_trans_image` を使ってください。

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "polar_trans_image", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `polar_trans_image`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![polar_trans_image: input → output](../../_fig/polar_trans_image.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![polar_trans_image: other inputs](../../_fig/polar_trans_image.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

直交座標→極座標変換(``cv2.warpPolar``)。画像中心を極の中心、
``min(H,W)/2`` を最大半径として、円環状の内容を展開する。
**出力の行 = 角度**(0〜2π を H 行、画面上で時計回り)、**列 = 半径**(0〜``min(H,W)/2`` を W 列)
= OpenCV の並び。中心まわりの輪は**縦の帯**になる。HALCON は幅 = 角度・高さ = 半径
(半径は 1 行 1 画素)なので、並びを合わせるには転置する。
未マッピングの画素は 0 埋め(``dst`` を事前ゼロクリアしてから、cv2 が返す
戻り値を読む ―― ``dst`` バッファ自体を読むと空になることがある実装上の
注意点がコードコメントに詳しい)。HALCON の ``polar_trans_image``
（Transform an image to polar coordinates）に相当。

``a``, ``b`` は未使用 ―― 中心と半径は画像サイズから自動的に決まり、
調整点は無い。

**何も写っていないフレーム(実測)**: 明るさが一様な画像を入れると、**明るさに関係なく空(全画素が背景 0)**になる。真っ白でも真っ黒でも同じで、明るさそのものでは何も検出しない。

## 詳しい使い方ガイド

- [gallery2d_geometry ファミリ ガイド](../guides/gallery2d_geometry.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
polar_trans_image 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_geometry](../../../../examples/gallery2d_geometry.py) — `py -3.11 examples/gallery2d_geometry.py`
- [poc_allsky_cloud_cover](../../../../examples/poc_allsky_cloud_cover.py) — `py -3.11 examples/poc_allsky_cloud_cover.py`
- [poc_gear_tooth_metrology](../../../../examples/poc_gear_tooth_metrology.py) — `py -3.11 examples/poc_gear_tooth_metrology.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`geometry`)

[rotate_img](rotate_img.md) · [deskew](deskew.md) · [rescale_img](rescale_img.md) · [affine_warp](affine_warp.md) · [sk_swirl](sk_swirl.md) · [mirror_image](mirror_image.md) · [transpose_region](transpose_region.md) · [rotate_image](rotate_image.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
