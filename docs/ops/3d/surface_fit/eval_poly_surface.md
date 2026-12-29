---
op: eval_poly_surface
dim: 3d
category: surface_fit
in: poly_surface × image2d × image2d
out: image2d
gpu: あり(許可リスト)
examples: [contours_to_terrain]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# eval_poly_surface — 3D `surface_fit` op

- **データ種**: `poly_surface × image2d × image2d` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.eval_poly_surface(model, x, y)` (実装を直接呼ぶなら `import match3d; match3d.eval_poly_surface(model, x, y)`、台帳から引くなら `ops3d.get("eval_poly_surface")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(6 画素)以上で GPU を選ぶ

## 使い方

model を (x,y) で評価 → z(x の shape で返す)。

*model* は :func:`fit_poly_surface` の返り(dict)。**fail-closed**: B スプライン
曲面/曲線の tck(FITPACK の list)を渡すと、以前は ``model["degree"]`` が
``TypeError: list indices must be integers...`` で落ちていた(2026-09-01 実測 7 回)。
多項式モデルと B スプラインモデルは中身が違うので、ここで明示的に拒否する
(ops3d 台帳側でも poly_surface / bspline_surface と型を分けてある)。

Raises ValueError: model が多項式モデル dict でない / 必須キー欠落。

## 背景知識ガイド(この op の手前にある物理・規約)

- [blas_threads_and_memory](../../math/guides/blas_threads_and_memory.md) — 行列分解が遅い理由の知識 — BLAS スレッド・キャッシュ・メモリ配置

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [contours_to_terrain](../../../../examples_3d/contours_to_terrain.py) — `py -3.11 examples_3d/contours_to_terrain.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fit_poly_surface](fit_poly_surface.md) · [surface_form_error](surface_form_error.md) · [background_flatten](background_flatten.md) · [polar_unwrap](../curvilinear/polar_unwrap.md) · [cylinder_flatten](../curvilinear/cylinder_flatten.md) · [cone_flatten](../curvilinear/cone_flatten.md) · [fit_zernike](../curvilinear/fit_zernike.md)

## 同カテゴリ(`surface_fit`)

[fit_poly_surface](fit_poly_surface.md) · [surface_form_error](surface_form_error.md) · [background_flatten](background_flatten.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
