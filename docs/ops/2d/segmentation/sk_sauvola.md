---
op: sk_sauvola
dim: 2d
category: segmentation
in: image
out: region
halcon: var_threshold
gpu: なし
examples: [gallery2d_segmentation, poc_matrix_code_reading, poc_segmentation_gauntlet, threshold_family_agreement]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# sk_sauvola — 2D `segmentation` op

- **データ種**: `image` → `region`
- **呼び出し**: `fullseye.apply(img, "sk_sauvola", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `var_threshold`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![sk_sauvola: input → output](../../_fig/sk_sauvola.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![sk_sauvola: knob a sweep](../../_fig/sk_sauvola.a.jpg)


**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![sk_sauvola: other inputs](../../_fig/sk_sauvola.inputs.jpg)

*カラー (H,W,3) の入力は載せていない: この op は色チャネルを 3 本目の空間軸として扱う(色を跨ぐ)ため。チャネルごとに分けて呼ぶこと。*

## 使い方

Sauvola の局所適応しきい値。各ピクセル周辺の局所平均・標準偏差からローカルにしきい値を決める手法で、照明ムラのある文書画像の二値化(文字抽出)向けに設計されている。

HALCON の `var_threshold`(Threshold an image by local mean and standard deviation analysis.)に相当。実装は ``v > filters.threshold_sauvola(v, window_size=2*int(a*6)+3, r=0.5)`` —— a は局所窓のサイズを 3〜15(奇数)に振る(小さいほど照明ムラに強いが計算が細かくノイズにも敏感)。b は 0.5(既定)以下なら使わず、0.5 を超えると窓を 1 + 12 (b − 0.5) 倍に広げる(奇数に揃える。b = 1 で 7 倍、a = 1 なら 105 px)。広げた窓が画像の短い辺より大きい時は断る。k は skimage の既定値 0.2。R は階調幅の半分(8 bit の 128 に当たる 0.5)—— skimage の既定は float を -1〜1 とみなし 1.0 になる。

**a だけなら窓は最大 15 px**(R087 の 11 件の 06): Sauvola と Pietikäinen(2000)は線の太さより十分大きい窓を前提にしている。太さ 2〜18 px の線を描いた作り物の頁(照明の傾きと雑音つき)で、インクの F 値は窓 9(a = 0.5)で78.4、窓 15(a = 1)で 92.1、窓 51 なら 99.9。18 px の線ではインクの 35〜60 % が抜ける。線の太さが窓の半分を超えるなら b で窓を広げる: 同じ頁で a = 1 のまま b = 0.6(窓 33)・0.75(61)・1(105)の F は 99.9・99.9・99.7(numpy で書いた同じ式で測った値。scikit-image の ``threshold_sauvola`` を大きな ``window_size`` で直接使っても同じ)。

**端の扱い**: 端画素を重複させずに折り返す (d c b | a b c d、OpenCV の ``BORDER_REFLECT_101``)(実測。`tools/impl2/border_probe.py`)。

**一様な画像(実測)**: 既定のつまみでの入力輝度 → 全画素の値(0 は背景、1 は前景)は `0` → `0`, `0.01–1` → `1`。測定寸法は 24×24, 64×80、輝度の刻みは 0.01。

## 詳しい使い方ガイド

- [gallery2d_segmentation ファミリ ガイド](../guides/gallery2d_segmentation.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
sk_sauvola 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_segmentation](../../../../examples/gallery2d_segmentation.py) — `py -3.11 examples/gallery2d_segmentation.py`
- [poc_matrix_code_reading](../../../../examples/poc_matrix_code_reading.py) — `py -3.11 examples/poc_matrix_code_reading.py`
- [poc_segmentation_gauntlet](../../../../examples/poc_segmentation_gauntlet.py) — `py -3.11 examples/poc_segmentation_gauntlet.py`
- [threshold_family_agreement](../../../../examples/threshold_family_agreement.py) — `py -3.11 examples/threshold_family_agreement.py`

## 型が繋がる次の op(`region` を入力に取れる)

[identity](../misc/identity.md) · [reg_erode](../region/reg_erode.md) · [reg_dilate](../region/reg_dilate.md) · [reg_open](../region/reg_open.md) · [reg_close](../region/reg_close.md) · [fill_holes](../region/fill_holes.md) · [select_largest](../region/select_largest.md) · [remove_small](../region/remove_small.md)

## 同カテゴリ(`segmentation`)

[threshold](threshold.md) · [ptile_threshold](ptile_threshold.md) · [sigma_threshold](sigma_threshold.md) · [otsu](otsu.md) · [canny](canny.md) · [adaptive_gauss_thresh](adaptive_gauss_thresh.md) · [sk_otsu](sk_otsu.md) · [sk_li](sk_li.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
