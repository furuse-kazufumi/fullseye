---
op: cfa_to_rgb
dim: 2d
category: color
in: image
out: color
halcon: cfa_to_rgb
gpu: なし
examples: [gallery2d_color_artistic]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# cfa_to_rgb — 2D `color` op

- **データ種**: `image` → `color`
- **呼び出し**: `fullseye.apply(img, "cfa_to_rgb", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `cfa_to_rgb`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![cfa_to_rgb: input → output](../../_fig/cfa_to_rgb.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![cfa_to_rgb: knob a sweep](../../_fig/cfa_to_rgb.a.jpg)

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![cfa_to_rgb: other inputs](../../_fig/cfa_to_rgb.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

Bayer 生画像を双線形補間で RGB に変換する。 / Bilinearly demosaic a Bayer frame to RGB.

a で左上から BGGR / GBRG / RGGB / GRBG を選ぶ。b は未使用。両経路とも 8 bit に
量子化し、外周は直近の内側画素を複製する。高さか幅が 3 未満なら黒を返す。
OpenCV が無い場合は Fullseye の双線形補間を使う。位相が違うと色が入れ替わり、
正しい位相でも強い色の境界では色にじみが出る。

a selects BGGR / GBRG / RGGB / GRBG in order. b is unused. Both paths
quantise to 8 bits and copy the nearest interior pixel to the border.
Frames shorter or narrower than three pixels return black. Fullseye's
bilinear implementation runs without OpenCV. A wrong Bayer phase changes
the colours, and abrupt colour edges can bleed even with the correct phase.

線形 RGB 面の Bayer 標本からは、4 位相すべてで両経路が 8 bit の真値を厳密に復元した。
Both paths reconstructed the exact 8-bit affine RGB reference for all four Bayer phases.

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
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_color_artistic](../../../../examples/gallery2d_color_artistic.py) — `py -3.11 examples/gallery2d_color_artistic.py`

## 型が繋がる次の op(`color` を入力に取れる)

[identity](../misc/identity.md) · [trans_from_rgb](trans_from_rgb.md) · [trans_to_rgb](trans_to_rgb.md) · [linear_trans_color](linear_trans_color.md) · [principal_comp](principal_comp.md) · [rgb1_to_gray](rgb1_to_gray.md) · [rgb3_to_gray](rgb3_to_gray.md) · [access_channel](access_channel.md)

## 同カテゴリ(`color`)

[trans_from_rgb](trans_from_rgb.md) · [trans_to_rgb](trans_to_rgb.md) · [linear_trans_color](linear_trans_color.md) · [principal_comp](principal_comp.md) · [rgb1_to_gray](rgb1_to_gray.md) · [rgb3_to_gray](rgb3_to_gray.md) · [access_channel](access_channel.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
