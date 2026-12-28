---
op: xsk_blob_log
dim: 2d
category: features
in: image
out: feature
gpu: なし
examples: [gallery2d_features, poc_search_sweep_width]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# xsk_blob_log — 2D `features` op

- **データ種**: `image` → `feature`
- **呼び出し**: `fullseye.apply(img, "xsk_blob_log", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: なし(CPU 参照実装のみ)

![xsk_blob_log: input → output](../../_fig/xsk_blob_log.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![xsk_blob_log: knob a sweep](../../_fig/xsk_blob_log.a.jpg)

**つまみ b を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![xsk_blob_log: knob b sweep](../../_fig/xsk_blob_log.b.jpg)

## 使い方

ブロブ(斑点状構造)の検出数(LoG/DoG/DoH のいずれかで検出)。

skimage.feature の Laplacian of Gaussian(LoG)/ Difference of
Gaussian(DoG)/ Determinant of Hessian(DoH)のいずれか(このコードは
3 種を共通実装しており、どれを使うかは呼び出し元がどの op 名で
登録したか —— ``xsk_blob_log`` / ``xsk_blob_dog`` / ``xsk_blob_doh``
—— で決まる)を用いてブロブを検出し、その個数をそのまま返す
(feature 出力)。

``a`` が探索する最大スケール ``max_sigma`` を 5〜25 の範囲で振る
(大きいほど大きなブロブまで拾う)。``b`` が検出しきい値
``threshold`` を振る(小さいほど弱いブロブまで拾い、検出数が増えやすい):
LoG / DoG は 0.02〜0.17(線形)、**DoH は 0.001〜0.1(対数、``0.001·100^b``、
``b=0.5`` で skimage の既定 0.01)**。DoH の応答(スケール正規化したヘッセ行列式)は
LoG / DoG より 1 桁以上小さく、2026-11-05(敵対的検証 第 2 巡 P5)まで共通の
0.02〜0.17 を当てていたので、``xsk_blob_doh`` はどの設定でも 0 個だった
(σ=3〜6 のガウス斑点 5 個を skimage の既定は 5 個と数える)。3 手法は速度・精度が異なる(LoG が最も正確
だが遅く、DoH はエッジに強い一方、小さいブロブを苦手とする、等)。
DoH では画像の端を折り返してから検出し、中心が画像の中にあるものだけを数える
(skimage は外を 0 とみなすので、1.3.3 までは一様に明るい画像でも四隅などを数えていた)。

## 詳しい使い方ガイド

- [gallery2d_features ファミリ ガイド](../guides/gallery2d_features.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
xsk_blob_log 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`
- [poc_search_sweep_width](../../../../examples/poc_search_sweep_width.py) — `py -3.11 examples/poc_search_sweep_width.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
