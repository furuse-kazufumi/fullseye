---
op: ph_coherence_enhancing_diffusion
dim: 2d
category: physics
in: image
out: image
gpu: あり(許可リスト)
examples: [gallery2d_physics_alife_3d]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# ph_coherence_enhancing_diffusion — 2D `physics` op

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "ph_coherence_enhancing_diffusion", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

![ph_coherence_enhancing_diffusion: input → output](../../_fig/ph_coherence_enhancing_diffusion.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*出力は viridis 風の疑似カラー(暗い紫 = 小、黄 = 大)。距離・位相・向き・深度のような「量の場」を読むため。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![ph_coherence_enhancing_diffusion: knob a sweep](../../_fig/ph_coherence_enhancing_diffusion.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![ph_coherence_enhancing_diffusion: knob b sweep](../../_fig/ph_coherence_enhancing_diffusion.b.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![ph_coherence_enhancing_diffusion: other inputs](../../_fig/ph_coherence_enhancing_diffusion.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

Weickert coherence-enhancing diffusion (HALCON ``coherence_enhancing_diff``).

Builds the structure tensor J_rho = G_rho * (grad I_sigma . grad I_sigma^T),
eigendecomposes it, and diffuses with a tensor whose ALONG-structure eigenvalue
grows with local coherence (mu1-mu2)^2 while the ACROSS-structure eigenvalue
stays small — so noise is smoothed along coherent lines/flow without blurring
across them. Update  I <- I + dt * div(D grad I). ``a`` sets the step count,
``b`` the integration scale rho.

No flux crosses the border: the result is that of the image mirrored at its
borders, and the mean is conserved. The central differences do not obey the
maximum principle; a sharp edge can overshoot by about a tenth of its height.

## 詳しい使い方ガイド

- [gallery2d_physics_alife_3d ファミリ ガイド](../guides/gallery2d_physics_alife_3d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
ph_coherence_enhancing_diffusion 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_physics_alife_3d](../../../../examples/gallery2d_physics_alife_3d.py) — `py -3.11 examples/gallery2d_physics_alife_3d.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`physics`)

[ph_perona_malik](ph_perona_malik.md) · [ph_reaction_diffusion](ph_reaction_diffusion.md) · [ph_heat_flow](ph_heat_flow.md) · [ph_mean_curvature_motion](ph_mean_curvature_motion.md) · [ph_total_variation_flow](ph_total_variation_flow.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
