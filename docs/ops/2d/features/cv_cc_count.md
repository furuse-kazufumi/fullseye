---
op: cv_cc_count
dim: 2d
category: features
in: region
out: feature
halcon: connection
gpu: 鎖の中だけ(lbl_cv_cc_count)
examples: [gallery2d_features, genspark_external_review]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# cv_cc_count — 2D `features` op

- **データ種**: `region` → `feature`
- **呼び出し**: `fullseye.apply(img, "cv_cc_count", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **名前付き選択肢**  `check_connectivity`. 対角の接触で個数が変わる場合に両方の個数を知らせる。
  `fullseye.apply(image, "cv_cc_count", params={...})` · `{"op": "cv_cc_count", "params": {...}}` · `--params`
- **HALCON 相当**: `connection`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: 鎖の中だけ(`lbl_cv_cc_count`)。隣の段も GPU のパイプラインでは GPU に載せたまま走る。単独の呼び出しは `device="cuda"` でも CPU(単独では CPU に勝たないと実測した)

![cv_cc_count: input → output](../../_fig/cv_cc_count.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![cv_cc_count: stages](../../_fig/cv_cc_count.chain.jpg)

## 使い方

連結成分数のカウント(1 スカラー特徴量、OpenCV 実装)。二値領域中の連結成分(前景の塊)の個数を数える —— 背景ラベル分の 1 を引いてから返す。

HALCON の `connection`(Compute connected components of a region.)に相当(近似。分割結果ではなく個数のみを返す)。実装は ``cv2.connectedComponents`` で 8 連結の個数を求める。a, b は未使用。

既定では連結性の差を調べない。``fullseye.apply(..., check_connectivity=True)`` を指定すると、4 連結と 8 連結の個数が異なる場合に両方を知らせる。 The default counts with 8-connectivity alone. Pass ``check_connectivity=True`` to ``fullseye.apply`` to report both counts when 4- and 8-connectivity disagree.

## 詳しい使い方ガイド

- [gallery2d_features ファミリ ガイド](../guides/gallery2d_features.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
threshold 0.50 0.50
cv_cc_count 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`
- [genspark_external_review](../../../../examples/genspark_external_review.py) — `py -3.11 examples/genspark_external_review.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
