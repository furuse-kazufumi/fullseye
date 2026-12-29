---
op: shadow_raycast
dim: 3d
category: render
in: mesh × vector
out: image2d
gpu: なし
examples: [itokawa_regolith_hero]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# shadow_raycast — 3D `render` op

- **データ種**: `mesh × vector` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.shadow_raycast(V, F, light, *, pose=None, intrinsics=None, width: 'int' = 256, height: 'int' = 256, angular_diameter_deg: 'float' = 0.0, samples: 'int' = 1, grid=None, bias=None) -> 'np.ndarray'` (実装を直接呼ぶなら `import render_shadow; render_shadow.shadow_raycast(V, F, light, *, pose=None, intrinsics=None, width: 'int' = 256, height: 'int' = 256, angular_diameter_deg: 'float' = 0.0, samples: 'int' = 1, grid=None, bias=None) -> 'np.ndarray'`、台帳から引くなら `ops3d.get("shadow_raycast")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

メッシュへ直接レイを飛ばして太陽光の可視性 (H,W) ∈ [0,1] を返す(shadow map 不使用)。

``1=完全に照らされる`` / ``0=完全な影``。背景画素は 1.0。``light`` は平行光の方向
(シーン→太陽)。``angular_diameter_deg`` は光源の視直径(太陽 = 0.53°)で、0 なら
ハード影、正なら角半径の円盤内へ ``samples`` 方向をばらまいて平均する ―― 半影の幅は
「遮蔽物までの距離 × tan(視直径/2)」の幾何どおり(小惑星スケールでは数 cm = 硬い影)。
法線が光に背く画素(自己陰)は 0。``bias`` はレイ原点を法線方向へ浮かせる量(既定 =
シーン対角 × 1e-5、自己交差の回避)。``grid`` は光源空間の 2-D 格子の一辺セル数
(既定 ``None`` = 面数から :func:`auto_grid`。結果は格子に依らず同じ、速度だけ変わる)。

honest: 交差は Möller-Trumbore(両面)、加速は 2-D binning(平行光専用。点光源は
``cast_shadow`` を使う)。透明・多重反射・カラー影は扱わない。
fail-closed: 退化メッシュ・不正光源・非正サイズ・負の視直径/サンプル数は ``ValueError``。

## 背景知識ガイド(この op の手前にある物理・規約)

- [blender_interop](../guides/blender_interop.md) — Blender との併用 — 形を作って fullseye で測る(軸・単位・正解データの罠)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [itokawa_regolith_hero](../../../../examples_3d/itokawa_regolith_hero.py) — `py -3.11 examples_3d/itokawa_regolith_hero.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fit_poly_surface](../surface_fit/fit_poly_surface.md) · [eval_poly_surface](../surface_fit/eval_poly_surface.md) · [surface_form_error](../surface_fit/surface_form_error.md) · [background_flatten](../surface_fit/background_flatten.md) · [polar_unwrap](../curvilinear/polar_unwrap.md) · [cylinder_flatten](../curvilinear/cylinder_flatten.md) · [cone_flatten](../curvilinear/cone_flatten.md)

## 同カテゴリ(`render`)

[project_points](project_points.md) · [render_point_depth](render_point_depth.md) · [points_render](points_render.md) · [render_volume_projection](render_volume_projection.md) · [render_shaded](render_shaded.md) · [ambient_occlusion](ambient_occlusion.md) · [cast_shadow](cast_shadow.md) · [phong_shade](phong_shade.md)

---
*Provenance: render_shadow.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
