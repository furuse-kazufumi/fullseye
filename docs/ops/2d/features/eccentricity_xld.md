---
op: eccentricity_xld
dim: 2d
category: features
in: contour
out: match
halcon: eccentricity_xld
gpu: なし
examples: [gallery2d_features]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# eccentricity_xld — 2D `features` op

- **データ種**: `contour` → `match`
- **呼び出し**: `fullseye.apply(img, "eccentricity_xld", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `eccentricity_xld`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![eccentricity_xld: input → output](../../_fig/eccentricity_xld.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

*つまみ b は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。*

**段階**(前置きの op → この op。左から順):

![eccentricity_xld: stages](../../_fig/eccentricity_xld.chain.jpg)

## 使い方

``eccentricity`` の輪郭版。最大の輪郭について ``(Anisometry, Bulkiness,
StructureFactor)`` を ``match`` データ種の 3 成分ベクトルで返す。HALCON の
``eccentricity_xld``（Shape features derived from the ellipse parameters of
contours or polygons.）**と同じ 3 値・同じ式**。

OpenCV があれば従来の cv2.moments、無ければ単純多角形の面積を倍精度で積分する。a、b は未使用。点が 5 個未満か面積ゼロの場合、eccentricity は (1,1,0)、moments は 0 を返す。

両経路とも短半径 Rb を 1e-9 px 以上、面積 A を 1e-9 px² 以上として計算する。下限未満では結果が倍率に依存する。自己交差で正定値共分散を得られない場合、Fullseye はエラーを返す。 極端に小さい、または大きい座標・寸法ではアンダーフローやオーバーフローがあり得る。 NaN・無限大は通常拒否する。allow_nonfinite 指定時も Fullseye は有限値を要求する。OpenCV 側の結果は処理系に依存する。

空または点数不足なら知らせを出し、従来の代替値を返す。 An empty contour or too few points triggers a warning and returns the legacy placeholder. 面積ゼロの場合も知らせを出す。 Zero enclosed area also triggers a warning.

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
sk_find_contours 0.50 0.50
eccentricity_xld 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`

## 型が繋がる次の op(`match` を入力に取れる)

[identity](../misc/identity.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
