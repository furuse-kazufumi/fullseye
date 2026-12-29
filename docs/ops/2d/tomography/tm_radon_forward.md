---
op: tm_radon_forward
dim: 2d
category: tomography
in: image
out: image
gpu: なし
examples: [gallery2d_physics_alife_3d]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# tm_radon_forward — 2D `tomography` op

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "tm_radon_forward", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: なし(CPU 参照実装のみ)

![tm_radon_forward: input → output](../../_fig/tm_radon_forward.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![tm_radon_forward: knob a sweep](../../_fig/tm_radon_forward.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![tm_radon_forward: knob b sweep](../../_fig/tm_radon_forward.b.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![tm_radon_forward: other inputs](../../_fig/tm_radon_forward.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

Forward Radon projection: treat ``v`` as a slice image and integrate it
along parallel rays to build a sinogram (rows = angles, cols = detector),
refit to the original HxW. ``a`` sets how many angles are acquired
(``n = round(H*a)`` clamped to 8..360 -- the sparse-view knob), ``b`` sets the
angular span (``span = 180*min(1, 0.5+b)`` deg: b < 0.5 is limited-angle CT,
b >= 0.5 -- including the default b = 0.5 -- is the full [0,180) span that
``tm_fbp_reconstruct`` / ``tm_sart_reconstruct`` / ``tm_backproject_unfiltered``
assume, so the natural chain forward -> inverse round-trips at default knobs).
Uses ``skimage.transform.radon`` when available, else the NumPy
rotate-and-sum Radon transform.

For H != W the diagonal of the slice is squeezed into the W columns. The
inverse ops cannot see that (they read one column as one pixel), so the object
would come back at another place and size. Pad the slice to a square first
when the sinogram is to be reconstructed.

**何も写っていないフレーム(実測)**: 明るさが一様な画像を入れると、**明るさに関係なく空(全画素が背景 0)**になる。真っ白でも真っ黒でも同じで、明るさそのものでは何も検出しない。

## 詳しい使い方ガイド

- [gallery2d_physics_alife_3d ファミリ ガイド](../guides/gallery2d_physics_alife_3d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
tm_radon_forward 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_physics_alife_3d](../../../../examples/gallery2d_physics_alife_3d.py) — `py -3.11 examples/gallery2d_physics_alife_3d.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`tomography`)

[tm_fbp_reconstruct](tm_fbp_reconstruct.md) · [tm_sart_reconstruct](tm_sart_reconstruct.md) · [tm_backproject_unfiltered](tm_backproject_unfiltered.md) · [tm_sinogram_denoise](tm_sinogram_denoise.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
