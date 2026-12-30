---
op: affine_trans_image
dim: 2d
category: geometry
in: image
out: image
halcon: affine_trans_image
gpu: あり(affine_trans_image)
examples: [gallery2d_geometry, poc_change_detection_misreg]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# affine_trans_image — 2D `geometry` op

- 2.0.0 では `affine_trans_image_size` の処理が名前どおりになります。 現在の結果を得るには `affine_trans_image` を使ってください。
- `affine_trans_image` の互換別名は `affine_warp`。

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "affine_trans_image", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `affine_trans_image`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: あり(`affine_trans_image`、`device="cuda"` で高速経路)

![affine_trans_image: input → output](../../_fig/affine_trans_image.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![affine_trans_image: knob a sweep](../../_fig/affine_trans_image.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![affine_trans_image: knob b sweep](../../_fig/affine_trans_image.b.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![affine_trans_image: other inputs](../../_fig/affine_trans_image.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

回転(``-20°〜+20°``、``a`` で決まる)とせん断(``b`` で決まる)を組み
合わせた一般的なアフィン変換。中心を基準に ``ndimage.affine_transform`` を
適用し、枠外は反射で埋める。HALCON の ``affine_trans_image``（Apply an
arbitrary affine 2D transformation to images.）に相当(HALCON は任意の
2x3/3x3 変換行列を直接渡せるが、ここでは回転+せん断の 2 パラメータ化に
限定した近似)。

``a`` が回転角、``b`` がせん断量を振る。両方が使われる。平行移動・独立な
拡大縮小はこの op では表現できない。

## 詳しい使い方ガイド

- [gallery2d_geometry ファミリ ガイド](../guides/gallery2d_geometry.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
affine_trans_image 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_geometry](../../../../examples/gallery2d_geometry.py) — `py -3.11 examples/gallery2d_geometry.py`
- [poc_change_detection_misreg](../../../../examples/poc_change_detection_misreg.py) — `py -3.11 examples/poc_change_detection_misreg.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`geometry`)

[rotate_img](rotate_img.md) · [deskew](deskew.md) · [rescale_img](rescale_img.md) · [affine_warp](affine_warp.md) · [sk_swirl](sk_swirl.md) · [mirror_image](mirror_image.md) · [transpose_region](transpose_region.md) · [rotate_image](rotate_image.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
