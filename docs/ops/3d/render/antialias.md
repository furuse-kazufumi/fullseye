---
op: antialias
dim: 3d
category: render
in: image2d
out: image2d
gpu: なし
examples: [render_ssaa]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# antialias — 3D `render` op

- **データ種**: `image2d` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.antialias(hi_res_image, ss, filter: 'str' = 'box') -> 'np.ndarray'` (実装を直接呼ぶなら `import render_ssaa; render_ssaa.antialias(hi_res_image, ss, filter: 'str' = 'box') -> 'np.ndarray'`、台帳から引くなら `ops3d.get("antialias")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

高解像画像を整数倍 ``ss`` で縮小(area-average anti-aliasing)。

``hi_res_image`` は ``(H*ss, W*ss)`` または ``(H*ss, W*ss, C)`` の float 画像。各
``ss×ss`` ブロックを重み付き平均して ``(H, W[, C])`` を返す。``filter``:

  * ``"box"``   — 等重み平均(正確な面積平均、SSAA の標準)。
  * ``"gauss"`` — ブロック中心を重く見るガウス重み(σ = ss/2、僅かに柔らかい)。

Fail-closed: ``ss`` は 1 以上の整数、入力は 2D / 3D、各辺は ``ss`` で割り切れること。
非有限値があれば ``ValueError``(平均で NaN が伝播しないよう確保前に拒否)。

空の入力(``hi_res_image`` が 0 要素)は ValueError。

## 背景知識ガイド(この op の手前にある物理・規約)

- [blender_interop](../guides/blender_interop.md) — Blender との併用 — 形を作って fullseye で測る(軸・単位・正解データの罠)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [render_ssaa](../../../../examples_3d/render_ssaa.py) — `py -3.11 examples_3d/render_ssaa.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fit_poly_surface](../surface_fit/fit_poly_surface.md) · [eval_poly_surface](../surface_fit/eval_poly_surface.md) · [surface_form_error](../surface_fit/surface_form_error.md) · [background_flatten](../surface_fit/background_flatten.md) · [polar_unwrap](../curvilinear/polar_unwrap.md) · [cylinder_flatten](../curvilinear/cylinder_flatten.md) · [cone_flatten](../curvilinear/cone_flatten.md)

## 同カテゴリ(`render`)

[project_points](project_points.md) · [render_point_depth](render_point_depth.md) · [points_render](points_render.md) · [render_volume_projection](render_volume_projection.md) · [render_shaded](render_shaded.md) · [ambient_occlusion](ambient_occlusion.md) · [cast_shadow](cast_shadow.md) · [phong_shade](phong_shade.md)

---
*Provenance: render_ssaa.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
