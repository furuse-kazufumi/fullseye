---
op: mean_image
dim: 2d
category: smoothing
in: image
out: image
halcon: mean_image
gpu: あり(mean_image@twin)
examples: [gallery2d_smoothing_rank, poc_document_scan, poc_focus_stacking, poc_white_balance]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# mean_image — 2D `smoothing` op

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "mean_image", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **名前付き選択肢**  `border` (constant, mirror, nearest, reflect, wrap). 実行記録には使用した濃淡変換式と境界規則を表示する。
  `fullseye.apply(image, "mean_image", params={...})` · `{"op": "mean_image", "params": {...}}` · `--params`
- **HALCON 相当**: `mean_image`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: あり(`mean_image@twin`、`device="cuda"` で高速経路)

![mean_image: input → output](../../_fig/mean_image.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![mean_image: knob a sweep](../../_fig/mean_image.a.jpg)

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![mean_image: other inputs](../../_fig/mean_image.inputs.jpg)

*カラー (H,W,3) の入力は載せていない: この op は色チャネルを 3 本目の空間軸として扱う(色を跨ぐ)ため。チャネルごとに分けて呼ぶこと。*

## 使い方

既定の境界は ``reflect`` (2 1 | 1 2 3 4 5 | 5 4)。矩形平均フィルタ(box filter)。HALCON の ``mean_image``（Smooth by
averaging.）に相当する近似で、注目画素を一辺 k の窓の平均で置き換える。

``a`` が窓の一辺 k を ``{3,5,7,9}`` の 4 段階(``_k(a)``)で振る。``b`` は
未使用。ガウシアンより速いが、エッジがぼやけずに角ばったブロック状の
アーティファクトを残しやすい。

NaN を含む画像では NaN がその画素を参照する平均窓の出力へ伝播する。

``border`` で ``constant`` (0)、``nearest`` (端の繰り返し)、``reflect`` (端を含む鏡映)、``mirror`` (端を含まない鏡映) を指定できる。 Set ``border`` to choose zero fill, repetition, or reflection with or without the edge sample.

濃淡変換式と平滑化の境界規則は各処理段の記録に残り、警告は出ない。
Stage records show the grey formula for colour conversion and the border rule for smoothing without a warning.

## 詳しい使い方ガイド

- [gallery2d_smoothing_rank ファミリ ガイド](../guides/gallery2d_smoothing_rank.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
mean_image 0.35 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_smoothing_rank](../../../../examples/gallery2d_smoothing_rank.py) — `py -3.11 examples/gallery2d_smoothing_rank.py`
- [poc_document_scan](../../../../examples/poc_document_scan.py) — `py -3.11 examples/poc_document_scan.py`
- [poc_focus_stacking](../../../../examples/poc_focus_stacking.py) — `py -3.11 examples/poc_focus_stacking.py`
- [poc_white_balance](../../../../examples/poc_white_balance.py) — `py -3.11 examples/poc_white_balance.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](gaussian.md) · [mean_box](mean_box.md) · [mean_box_wh](mean_box_wh.md) · [bilateral](bilateral.md) · [kuwahara](kuwahara.md) · [unsharp](unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`smoothing`)

[gaussian](gaussian.md) · [mean_box](mean_box.md) · [mean_box_wh](mean_box_wh.md) · [bilateral](bilateral.md) · [kuwahara](kuwahara.md) · [unsharp](unsharp.md) · [sk_tv](sk_tv.md) · [sk_wavelet](sk_wavelet.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
