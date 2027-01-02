---
op: rgb1_to_gray
dim: 2d
category: color
in: color
out: image
halcon: rgb1_to_gray
gpu: なし
examples: [colour_subpixel_edge, gallery2d_color_artistic]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# rgb1_to_gray — 2D `color` op

- ここに統合: [`rgb3_to_gray`](rgb3_to_gray.md)（1.4.5 以降）。

- **データ種**: `color` → `image`
- **呼び出し**: `fullseye.apply(img, "rgb1_to_gray", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **名前付き選択肢**  `method` (bt601, bt709, mean, custom), `weights`. 実行記録には使用した濃淡変換式と境界規則を表示する。
  `fullseye.apply(image, "rgb1_to_gray", params={...})` · `{"op": "rgb1_to_gray", "params": {...}}` · `--params`
- **HALCON 相当**: `rgb1_to_gray`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![rgb1_to_gray: input → output](../../_fig/rgb1_to_gray.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![rgb1_to_gray: stages](../../_fig/rgb1_to_gray.chain.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![rgb1_to_gray: other inputs](../../_fig/rgb1_to_gray.inputs.jpg)

## 使い方

RGB 画像を輝度（グレースケール）に変換する。HALCON の ``rgb1_to_gray`` /
``rgb3_to_gray``（RGB 画像をグレースケール画像に変換する）の両方が、
このひとつの実装に割り当てられている。

既定の濃淡変換は BT.601: 0.299 R + 0.587 G + 0.114 B。
``fullseye.apply(rgb, name, method="bt709")`` は RGB 順に (0.2126, 0.7152, 0.0722)、
``method="mean"`` は各 1/3。RGB 係数 ``weights`` を指定するときは非負で合計 1。
Set ``method="bt709"`` for (0.2126, 0.7152, 0.0722), ``method="mean"`` for
1/3 each, or pass three nonnegative RGB ``weights`` summing to 1. a and b are unused.

## 詳しい使い方ガイド

- [gallery2d_color_artistic ファミリ ガイド](../guides/gallery2d_color_artistic.md)

## 背景知識ガイド(この op の手前にある物理・規約)

- [colorimetry](../guides/colorimetry.md) — 測色と分光の知識 — 色は「分光 × 光源 × 観測者」でしか決まらない

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
cfa_to_rgb 0.50 0.50
rgb1_to_gray 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [colour_subpixel_edge](../../../../examples/colour_subpixel_edge.py) — `py -3.11 examples/colour_subpixel_edge.py`
- [gallery2d_color_artistic](../../../../examples/gallery2d_color_artistic.py) — `py -3.11 examples/gallery2d_color_artistic.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`color`)

[cfa_to_rgb](cfa_to_rgb.md) · [trans_from_rgb](trans_from_rgb.md) · [trans_to_rgb](trans_to_rgb.md) · [linear_trans_color](linear_trans_color.md) · [principal_comp](principal_comp.md) · [rgb3_to_gray](rgb3_to_gray.md) · [access_channel](access_channel.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
