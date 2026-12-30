---
op: distance_point_plane
dim: 3d
category: geometry
in: points × primitive
out: measurement
gpu: なし
examples: [geometry_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.1  # fullseye lib version this note was generated for
---

# distance_point_plane — 3D `geometry` op

- **データ種**: `points × primitive` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.distance_point_plane(p, plane_pt, n)` (実装を直接呼ぶなら `import match3d; match3d.distance_point_plane(p, plane_pt, n)`、台帳から引くなら `ops3d.get("distance_point_plane")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

点から平面までの距離を返す(符号なし、入力座標と同じ単位)。

``|(p − plane_pt)·n̂|`` を float で返す(``n`` は内部で単位化)。符号は捨てるので、面のどちら側か
が要るなら ``(p − plane_pt) @ n̂`` を直接計算する。``p``, ``plane_pt``, ``n`` は数値の 2 または
3 ベクトル、次元の混在は ValueError。2-D では ``n`` を直線の法線として点-直線距離になる。
零ベクトルの ``n`` は知らせを出して 0 を返す。単位は入力座標の単位。
A zero normal triggers a warning and returns zero.
用途: ``fit_plane_3d`` / ``hough_plane_3d`` の面からの高さ、``surface_form_error`` の点群版
(残差を 1 点ずつ)。

$$d = \frac{\left| n_{x} ( p_{x} - q_{x} ) + n_{y} ( p_{y} - q_{y} ) + n_{z} ( p_{z} - q_{z} ) \right|}{\sqrt{n_{x}^{2} + n_{y}^{2} + n_{z}^{2}}}$$

d = `return` · p_x = `p[0]` · p_y = `p[1]` · p_z = `p[2]` · q_x = `plane_pt[0]` · q_y = `plane_pt[1]` · q_z = `plane_pt[2]` · n_x = `n[0]` · n_y = `n[1]` · n_z = `n[2]`


## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [geometry_metrology](../../../../examples_3d/geometry_metrology.py) — `py -3.11 examples_3d/geometry_metrology.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

[vol_gaussian_psf](../restoration/vol_gaussian_psf.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fresnel_reflectance](../optics/fresnel_reflectance.md) · [snell_angle](../optics/snell_angle.md)

## 同カテゴリ(`geometry`)

[line_from_2points](line_from_2points.md) · [plane_from_3points](plane_from_3points.md) · [angle_3points](angle_3points.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_line](distance_point_line.md) · [distance_line_line](distance_line_line.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
