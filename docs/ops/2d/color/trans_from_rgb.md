---
op: trans_from_rgb
dim: 2d
category: color
in: color
out: color
halcon: trans_from_rgb
gpu: なし
examples: [gallery2d_color_artistic, poc_leaf_disease_area, poc_solder_fillet_aoi]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# trans_from_rgb — 2D `color` op

- **データ種**: `color` → `color`
- **呼び出し**: `fullseye.apply(img, "trans_from_rgb", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `trans_from_rgb`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![trans_from_rgb: input → output](../../_fig/trans_from_rgb.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![trans_from_rgb: knob a sweep](../../_fig/trans_from_rgb.a.jpg)

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![trans_from_rgb: stages](../../_fig/trans_from_rgb.chain.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![trans_from_rgb: other inputs](../../_fig/trans_from_rgb.inputs.jpg)

## 使い方

RGB 画像を別の色空間（HSV / Lab / YUV / XYZ）へ変換する。HALCON の
``trans_from_rgb``（RGB 色空間から任意の色空間への変換）に相当。

OpenCV があれば ``cv2.cvtColor`` を使う。無い環境で NumPy 実装を使うのは、
OpenCV の 8bit 出力と全画素が一致する HSV だけ。Lab / YUV / XYZ は丸めが
1--2 LSB 異なる近似を返さず、``MissingBackendError`` で
``fullseye[opencv]`` を案内して断る。
Without OpenCV, only the bit-exact HSV conversion uses NumPy; Lab, YUV and
XYZ raise ``MissingBackendError`` instead of returning a 1--2 LSB approximation.

a は変換先を 4 通り（HSV, Lab, YUV, XYZ の順）から選ぶ
（``min(3, int(a * 4))``）。b は未使用。

**HSV の H は OpenCV の 0〜179（2 度刻み）を 255 で割った値**で、色相環の 1 周が
0〜180/255（約 0.706）に当たる。0〜1 の色相が要るときは ``H * 255 / 180``
（青 = 240 度は 0.4706、``colorsys`` では 0.6667）。S と V は 0〜1。
8bit 量子化を経由するため、
逆変換（``trans_to_rgb``）と組み合わせても厳密には可逆でない。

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
trans_from_rgb 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_color_artistic](../../../../examples/gallery2d_color_artistic.py) — `py -3.11 examples/gallery2d_color_artistic.py`
- [poc_leaf_disease_area](../../../../examples/poc_leaf_disease_area.py) — `py -3.11 examples/poc_leaf_disease_area.py`
- [poc_solder_fillet_aoi](../../../../examples/poc_solder_fillet_aoi.py) — `py -3.11 examples/poc_solder_fillet_aoi.py`

## 型が繋がる次の op(`color` を入力に取れる)

[identity](../misc/identity.md) · [trans_to_rgb](trans_to_rgb.md) · [linear_trans_color](linear_trans_color.md) · [principal_comp](principal_comp.md) · [rgb1_to_gray](rgb1_to_gray.md) · [rgb3_to_gray](rgb3_to_gray.md) · [access_channel](access_channel.md) · [edges_color](../edges/edges_color.md)

## 同カテゴリ(`color`)

[cfa_to_rgb](cfa_to_rgb.md) · [trans_to_rgb](trans_to_rgb.md) · [linear_trans_color](linear_trans_color.md) · [principal_comp](principal_comp.md) · [rgb1_to_gray](rgb1_to_gray.md) · [rgb3_to_gray](rgb3_to_gray.md) · [access_channel](access_channel.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
