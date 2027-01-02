---
op: polar_trans_region_inv
dim: 2d
category: geometry
in: region
out: region
halcon: polar_trans_region_inv
gpu: なし
examples: [gallery2d_geometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# polar_trans_region_inv — 2D `geometry` op

- **データ種**: `region` → `region`
- **呼び出し**: `fullseye.apply(img, "polar_trans_region_inv", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **HALCON 相当**: `polar_trans_region_inv`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

![polar_trans_region_inv: input → output](../../_fig/polar_trans_region_inv.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![polar_trans_region_inv: stages](../../_fig/polar_trans_region_inv.chain.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![polar_trans_region_inv: other inputs](../../_fig/polar_trans_region_inv.inputs.jpg)

## 使い方

極座標表現を通常の直交座標（デカルト座標）へ逆変換する（``cv2.warpPolar`` の逆写像モード）。中心から半径 ``min(h,w)/2`` の円盤の外側は 0 で埋め、``_rebinarise`` により 0.5 しきい値で二値領域に戻す。a, b は未使用（``polar_trans_image_inv`` と同じ ``_sh_geom`` の ``polar_inv`` 分岐を共有）。

HALCON の ``polar_trans_region_inv``（極座標領域を元のデカルト座標系の領域に戻す演算）に相当。実装上、円盤境界付近 1 画素程度は補間の丸めで非決定的になりうるため外側を明示的に 0 で塗って安全側に倒している（2026-09-02 修正済み、詳細は ``_sh_geom`` の ``polar_inv`` 分岐のコメント参照）。

OpenCV が無い場合は倍精度の双線形補間で計算し、0.5 を超えた画素を領域にする。測った範囲(一辺 31〜512 の段差・市松・雑音の領域)で、OpenCV と違った画素は全体の 0.4 % 以下。違う画素は 0 と 1 が入れ替わる。

## 詳しい使い方ガイド

- [gallery2d_geometry ファミリ ガイド](../guides/gallery2d_geometry.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
threshold 0.50 0.50
polar_trans_region_inv 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_geometry](../../../../examples/gallery2d_geometry.py) — `py -3.11 examples/gallery2d_geometry.py`

## 型が繋がる次の op(`region` を入力に取れる)

[identity](../misc/identity.md) · [reg_erode](../region/reg_erode.md) · [reg_dilate](../region/reg_dilate.md) · [reg_open](../region/reg_open.md) · [reg_close](../region/reg_close.md) · [fill_holes](../region/fill_holes.md) · [select_largest](../region/select_largest.md) · [remove_small](../region/remove_small.md)

## 同カテゴリ(`geometry`)

[rotate_img](rotate_img.md) · [deskew](deskew.md) · [rescale_img](rescale_img.md) · [affine_warp](affine_warp.md) · [sk_swirl](sk_swirl.md) · [mirror_image](mirror_image.md) · [transpose_region](transpose_region.md) · [rotate_image](rotate_image.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
