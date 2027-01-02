---
op: cv_corner_harris
dim: 2d
category: edges
in: image
out: image
halcon: points_harris
gpu: なし
examples: [gallery2d_edges]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# cv_corner_harris — 2D `edges` op

- **データ種**: `image` → `image`
- **呼び出し**: `fullseye.apply(img, "cv_corner_harris", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `points_harris`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![cv_corner_harris: input → output](../../_fig/cv_corner_harris.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*出力は viridis 風の疑似カラー(暗い紫 = 小、黄 = 大)。距離・位相・向き・深度のような「量の場」を読むため。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![cv_corner_harris: other inputs](../../_fig/cv_corner_harris.inputs.jpg)

## 使い方

Harris コーナー応答(OpenCV 実装)。sk_corner_harris と同じ Harris の考え方だが、勾配計算・平滑化のブロックサイズなどを固定パラメータで計算するOpenCV 版。

HALCON の `points_harris` に相当(近似)。実装は ``cv2.cornerHarris(v, blockSize=3, ksize=3, k=0.04)`` を ``signed01`` で ``[0,1]`` へ写した値 —— blockSize(近傍サイズ)・ksize(Sobel 開口)・k(Harris の自由パラメータ)はすべて固定。a, b は未使用 —— skimage 版と違いスケールを振る仕組みが無い、素の Harris 応答。2026-11-05(敵対的検証 第 2 巡 P11)までは blockSize=2 で、偶数の窓の中心が半画素ずれ、応答が右下へ 0.5 px 片寄っていた。

H×W と H×W×1 のグレースケール画像を受け取り、H×W を返す。カラーは先に白黒に変換する。

OpenCV が無い場合は、Sobel 勾配の積を 3×3 窓で足して構造テンソルを作る。float32 の応答範囲を超える入力は断る。行列式からトレースの二乗の 0.04 倍を引く。微分と窓の両方で端の画素を繰り返さずに鏡映する。同じ応答は同じ値に写す。最大絶対応答が 1e-8 以下なら一律に 0.5 を返すため、この境界の近くでは丸めにより応答の有無が変わり、出力に最大 0.5 の段差が生じ得る。実測ではコーヒー画像の切り出し(画素値の幅 0.047)と宇宙飛行士の画像の切り出し(幅 0.036)の両方で、経路間の出力差が 0.5 に達した。この境界から離れた絵では、測った差は最大 2e-6。

**値の比較可能性(実測)**: 出力を**その画像の最大値で正規化**している(出力の最大が常に 1.0、入力を定数倍しても出力が変わらない)。したがって**画像をまたいで値を比較できない** —— 同じ強さの特徴でも、その画像の中で最も強い特徴が何かによって値が変わる。弱い特徴しか無い画像では雑音が 1.0 まで持ち上がる。画像間で比べたいときは、共通の基準で割り直すこと。

**同じ処理の別実装(実測、`docs/IMPL_DIFFERENTIAL.md`)**: 同じ入力・同じ a, b での内部の差(振れ幅に対する比。5e-3 未満が一致)は `sk_corner_harris` 0.99。食い違う理由(つまみの写し方・窓・端・量子化・定義の違い)は表に書いてある。

## 詳しい使い方ガイド

- [gallery2d_edges ファミリ ガイド](../guides/gallery2d_edges.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
cv_corner_harris 0.40 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_edges](../../../../examples/gallery2d_edges.py) — `py -3.11 examples/gallery2d_edges.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`edges`)

[sobel_mag](sobel_mag.md) · [prewitt_mag](prewitt_mag.md) · [roberts_mag](roberts_mag.md) · [dog](dog.md) · [edge_transition_width](edge_transition_width.md) · [xdog](xdog.md) · [grad_dir](grad_dir.md) · [log](log.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
