---
op: structure_tensor_coherence
dim: 2d
category: texture
in: image
out: image
gpu: あり(許可リスト)
examples: [gallery2d_texture_freq]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# structure_tensor_coherence — 2D `texture` op

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "structure_tensor_coherence", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

![structure_tensor_coherence: input → output](../../_fig/structure_tensor_coherence.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*出力は viridis 風の疑似カラー(暗い紫 = 小、黄 = 大)。距離・位相・向き・深度のような「量の場」を読むため。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![structure_tensor_coherence: knob a sweep](../../_fig/structure_tensor_coherence.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![structure_tensor_coherence: knob b sweep](../../_fig/structure_tensor_coherence.b.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![structure_tensor_coherence: other inputs](../../_fig/structure_tensor_coherence.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

局所の**向きの揃い具合**(構造テンソルの異方度)を ``[0,1]`` で返す。

``(lambda1 - lambda2) / (lambda1 + lambda2)`` そのもの。``1`` は完全に一方向(理想的な縞)、
``0`` は等方(平坦面・白色雑音・十字の交点)。``a``/``b`` は
``structure_tensor_orientation`` と同じ 2 つのスケール。
1 画素しかない軸の勾配はゼロとする。 / A singleton axis has zero gradient.

**``structure_tensor_orientation`` と対で使う**: 向きの図は全画素に値が入るので、
向きが意味を持たない所も色がつく。この op を重みにして初めて「どこの向きを信じてよいか」
が分かる。

**適用条件と既知の落とし穴**: (1) ``b``(積分窓)が小さすぎるとテンソルの階数が 1 に
落ちて**どこでも 1 に貼りつく** —— 揃っているのではなく測れていない。(2) 2 方向が
同じ強さで交差する所(織物の交点・格子)では ``0`` に落ちる —— 「構造が無い」のでは
なく「向きが 1 つに決まらない」で、平坦面と区別できない。区別したいときは
``local_std`` を併記する。

跡が全画像最大の ``1e-6`` を下回る画素は ``0`` を返す(平坦面)。HALCON に対応する
単体 op は無い。

**一様な画像(実測)**: 既定のつまみでの入力輝度 → 全画素の出力値は `0–1` → `0`。測定寸法は 24×24, 64×80、輝度の刻みは 0.01。

## 詳しい使い方ガイド

- [gallery2d_texture_freq ファミリ ガイド](../guides/gallery2d_texture_freq.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
structure_tensor_coherence 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_texture_freq](../../../../examples/gallery2d_texture_freq.py) — `py -3.11 examples/gallery2d_texture_freq.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`texture`)

[std_filter](std_filter.md) · [local_bimodality](local_bimodality.md) · [local_std](local_std.md) · [scale_select_std](scale_select_std.md) · [bootstrap_std_error](bootstrap_std_error.md) · [structure_tensor_orientation](structure_tensor_orientation.md) · [gabor](gabor.md) · [sk_frangi](sk_frangi.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
