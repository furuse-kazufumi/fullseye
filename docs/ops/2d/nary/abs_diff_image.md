---
op: abs_diff_image
dim: 2d
category: nary
in: image × image
out: image
halcon: abs_diff_image
gpu: 鎖の中だけ(許可リスト)
examples: [gallery_nary_image_algebra]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# abs_diff_image — 2D `nary` op

- **データ種**: `image × image` → `image`
- **呼び出し**: 2 個の入力をリストで渡す `fullseye.apply([img1, img2], "abs_diff_image", a=0.5, b=0.5)`。グラフでも呼べる `g = fullseye.FullseyeGraph(); g.add("out", "abs_diff_image", ["$in1", "$in2"], a=0.5, b=0.5); g.run({"$in1": img1, "$in2": img2}, terminal="out")` (`$` 始まりが外から渡す入力)
- **HALCON 相当**: `abs_diff_image`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: 鎖の中だけ(許可リストの機械的 GPU 経路、CuPy)。隣の段も許可リストのときだけGPU に載せたまま走る。単独の呼び出しは CPU

## 使い方

2 枚の画像の差の絶対値。HALCON の ``abs_diff_image`` に相当。``out = clip(|I1 - I2| * (0.5 + 1.5a), 0, 1)``。変化検出の基本形で、符号を捨てる代わりに明暗どちらの変化も拾う。``b`` は未使用。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery_nary_image_algebra](../../../../examples/gallery_nary_image_algebra.py) — `py -3.11 examples/gallery_nary_image_algebra.py`

## 型が繋がる次の op(`image` を入力に取れる)

[identity](../misc/identity.md) · [gaussian](../smoothing/gaussian.md) · [mean_box](../smoothing/mean_box.md) · [mean_box_wh](../smoothing/mean_box_wh.md) · [bilateral](../smoothing/bilateral.md) · [kuwahara](../smoothing/kuwahara.md) · [unsharp](../smoothing/unsharp.md) · [median](../rank/median.md)

## 同カテゴリ(`nary`)

[add_image](add_image.md) · [sub_image](sub_image.md) · [mult_image](mult_image.md) · [div_image](div_image.md) · [max_image](max_image.md) · [min_image](min_image.md) · [bit_and](bit_and.md) · [bit_or](bit_or.md)

---
*Provenance: imgops_nary.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
