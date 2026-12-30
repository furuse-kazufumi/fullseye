---
op: orientation_region
dim: 2d
category: features
in: region
out: feature
halcon: orientation_region
gpu: あり(lbl_orientation_region)
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# orientation_region — 2D `features` op

- **データ種**: `region` → `feature`
- **呼び出し**: `fullseye.apply(img, "orientation_region", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `orientation_region`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: あり(`lbl_orientation_region`、`device="cuda"` で高速経路)

![orientation_region: input → output](../../_fig/orientation_region.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![orientation_region: stages](../../_fig/orientation_region.chain.jpg)

## 使い方

領域の主軸の向き θ / 180(θ は等価楕円の長軸の角、列軸から**画面上で反時計回り**・行は
下向き、[0, 180) 度。× 180 で度。実装は ``regionprops`` の ``orientation`` を
``(orientation + π/2) / π`` で写したもの。横向き(列軸の方向)は 0 と 1 の両方になりえたので
0 に畳む)。HALCON の
``orientation_region``（Orientation of a region.）と同じ向きの角 —— HALCON は最遠点で
向きを決めて -π..π のラジアンで返すが、ここは 180 度で畳んで [0,1) に正規化している。
``elliptic_axis`` の Phi(ラジアン)とは θ ≡ Phi (mod π) で一致する。

二次モーメントが等方で角度を求められないときは代わりに 0.5。

``a``, ``b`` は未使用。

空の領域では知らせを出し、従来の代替値を返す。 An empty region triggers a warning and returns the legacy placeholder. 二次モーメントが等しく主軸の無い形(正方形など)では知らせを出す。円に近い形の角度は画素の並びで決まる。短半径 10 px、軸比 1.05 の楕円では 20 回に 1 回、10 度を超えてずれる。 A shape without an axis, such as a square, triggers a warning. The angle of a nearly round shape depends on the pixels: for an ellipse with a minor half axis of 10 px and an axis ratio of 1.05, one in 20 is off by more than 10 degrees.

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
orientation_region 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
