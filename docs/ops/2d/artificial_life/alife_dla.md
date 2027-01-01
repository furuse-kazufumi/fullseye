---
op: alife_dla
dim: 2d
category: artificial-life
in: image
out: image
gpu: あり(許可リスト)
examples: [gallery2d_physics_alife_3d, sim2real_and_alife]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# alife_dla — 2D `artificial-life` op

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "alife_dla", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

![alife_dla: input → output](../../_fig/alife_dla.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![alife_dla: knob a sweep](../../_fig/alife_dla.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![alife_dla: knob b sweep](../../_fig/alife_dla.b.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![alife_dla: other inputs](../../_fig/alife_dla.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

Deterministic diffusion-limited-aggregation (DLA) growth proxy.

Witten-Sander DLA grows a cluster by releasing random walkers that stick on
contact; the walker density obeys a Laplace equation, so this op replaces the
random walkers by their *deterministic* mean field: the unclaimed image
brightness is diffused with a Gaussian Green's function to give a
concentration u, and each generation the cluster's Moore boundary attaches
exactly those cells whose concentration clears a stickiness threshold
(with the single strongest boundary cell always attaching, so growth never
stalls). Bright pixels (>= 0.75 of the image maximum, or the single brightest
pixel) are the seed. ``a`` sets the number of growth generations
1 + int(11a), ``b`` the stickiness: high b selects only the highest-
concentration tips (dendritic, screened growth), low b attaches nearly the
whole boundary (compact, Eden-like growth). Returns the 0/1 cluster.

**一様な画像(実測)**: 既定のつまみでの入力輝度 → 全画素の出力値は `0` → `0`, `0.01–1` → `1`。測定寸法は 24×24, 64×80、輝度の刻みは 0.01。

## 詳しい使い方ガイド

- [gallery2d_physics_alife_3d ファミリ ガイド](../guides/gallery2d_physics_alife_3d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
alife_dla 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_physics_alife_3d](../../../../examples/gallery2d_physics_alife_3d.py) — `py -3.11 examples/gallery2d_physics_alife_3d.py`
- [sim2real_and_alife](../../../../examples/sim2real_and_alife.py) — `py -3.11 examples/sim2real_and_alife.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`artificial-life`)

[alife_gray_scott](alife_gray_scott.md) · [alife_turing](alife_turing.md) · [alife_life_step](alife_life_step.md) · [alife_cyclic_ca](alife_cyclic_ca.md) · [alife_perona_malik](alife_perona_malik.md) · [alife_curvature_flow](alife_curvature_flow.md) · [alife_reaction_bz](alife_reaction_bz.md) · [alife_wolfram1d](alife_wolfram1d.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
