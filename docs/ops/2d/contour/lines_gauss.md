---
op: lines_gauss
dim: 2d
category: contour
in: image
out: contour
halcon: lines_gauss
gpu: なし
examples: [example_scratch_width, gallery2d_contour_measure, poc_solar_el_inspection, poc_weld_bead_scan_angle]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# lines_gauss — 2D `contour` op

- 2.0.0 では `lines_facet` の処理が名前どおりになります。 現在の結果を得るには `lines_gauss` を使ってください。

- **データ種**: `image` → `contour`
- **呼び出し**: `fullseye.apply(img, "lines_gauss", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `lines_gauss`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![lines_gauss: input → output](../../_fig/lines_gauss.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![lines_gauss: knob a sweep](../../_fig/lines_gauss.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![lines_gauss: knob b sweep](../../_fig/lines_gauss.b.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![lines_gauss: other inputs](../../_fig/lines_gauss.inputs.jpg)

*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*

## 使い方

線状構造(リッジ)検出。``skimage.filters.frangi``(血管様のリッジ強調
フィルタ)の応答をしきい値(``0.1+0.4*a``)で二値化し、連結成分を輪郭点群
として返す。HALCON の ``lines_gauss``（Detect lines and their width.）が
本来行う「線の中心線+幅の推定」ではなく、リッジ強調画像のしきい値化に
単純化している(線幅の情報は返らない近似)。

★既定(``b < 0.75``)の輪郭は**しきい値を超えた帯の画素の集合を np.where のラスタ順に
並べたもの**で、線に沿って並んでいない —— ``length_xld`` などの点の順序に依る量は
意味を持たない(幅 2 px・長さ 40 / 60 px の傷で length_xld 117 / 177 px)。線の長さ・
形を測るなら ``b >= 0.75`` の**中心線モード**を使う: 暗い線と明るい線の
どちらも、帯を細線化して線に沿って並べ、各点を Steger(1998)の式(線の幅に合わせた σ の
ガウス微分、ヘッセ行列の法線方向に輝度の極値へ)でサブピクセルの線の中心へ寄せる。
中心の無い点と 5 点に満たない切れ端は返さない(HALCON の中心線に当たる。線幅はやはり返らない)。

``a`` がリッジ検出のしきい値を振る。``b >= 0.75`` で中心線モード(既定 0.5 は帯の画素)。scikit-image が無い環境では ``MissingDependencyError``(何を入れればよいかを言う)で止まる —— 別の答えは返さない。

**極性も返さない**(2026-09-15 実測): 明るい地の暗線(0.6 の地に 0.1、幅 2 px)と
暗い地の明線(0.6 の地に 1.0)を同じ ``a`` で通すと、どちらも輪郭が出て
(a=0.5 で 3 本 / 280 点と 3 本 / 276 点)返り値からは区別できない。暗線だけが
要るなら ``bothat``(白トップハット ``tophat`` は暗線に 0 を返す)、明線だけなら
``tophat`` を先に掛ける。**幅を測る道は別の op**: 線に直交する測定線を
``gen_measure_rectangle2`` で張って ``measure_pairs``(measure1d 族)で両縁を取る。
ただし幅 1〜3 px はその op の危険域(エッジ間距離 / PSF 幅 < 3.09 で大きい側に
偏る)なので、画素以下の幅は輝度欠損の積分で測る(``examples/example_scratch_width.py``、
``poc_crack_width``)。使い分けの表は 2d/guides/gallery2d_contour_measure.md。

## 詳しい使い方ガイド

- [gallery2d_contour_measure ファミリ ガイド](../guides/gallery2d_contour_measure.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
lines_gauss 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [example_scratch_width](../../../../examples/example_scratch_width.py) — `py -3.11 examples/example_scratch_width.py`
- [gallery2d_contour_measure](../../../../examples/gallery2d_contour_measure.py) — `py -3.11 examples/gallery2d_contour_measure.py`
- [poc_solar_el_inspection](../../../../examples/poc_solar_el_inspection.py) — `py -3.11 examples/poc_solar_el_inspection.py`
- [poc_weld_bead_scan_angle](../../../../examples/poc_weld_bead_scan_angle.py) — `py -3.11 examples/poc_weld_bead_scan_angle.py`

## 型が繋がる次の op(`contour` を入力に取れる)

[identity](../misc/identity.md) · [select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [count_contours](../features/count_contours.md) · [total_length](../features/total_length.md) · [select_contours_xld](select_contours_xld.md)

## 同カテゴリ(`contour`)

[select_contours](select_contours.md) · [smooth_contours](smooth_contours.md) · [fit_line_contours](fit_line_contours.md) · [contours_to_region](contours_to_region.md) · [sk_find_contours](sk_find_contours.md) · [edges_sub_pix](edges_sub_pix.md) · [select_contours_xld](select_contours_xld.md) · [smooth_contours_xld](smooth_contours_xld.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
