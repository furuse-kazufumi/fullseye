---
op: distance_point_line
dim: 3d
category: geometry
in: points × primitive
out: measurement
halcon: distance_point_line
gpu: なし
examples: [geometry_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# distance_point_line — 3D `geometry` op

- **データ種**: `points × primitive` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.distance_point_line(p, line_pt, d)` (実装を直接呼ぶなら `import match3d; match3d.distance_point_line(p, line_pt, d)`、台帳から引くなら `ops3d.get("distance_point_line")`)
- **HALCON 相当**: `distance_point_line`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

点から直線(通過点と方向)までの垂直距離を返す(2-D / 3-D 共通)。

``w = p − line_pt`` の、方向 ``d̂`` に直交する成分の長さ ``|w − (w·d̂)d̂|`` を float で返す
(``d`` は内部で単位化。2-D/3-D 共通)。``p``, ``line_pt``, ``d`` は数値の 2 または 3 ベクトル、
次元の混在は ValueError。``d`` が零ベクトルなら ``|w|`` がそのまま返る。単位は入力座標の単位。
零方向では知らせを出す。A zero direction triggers a warning before returning the point-to-point distance.
用途: ``fit_line_3d`` の軸からの偏心、``line_from_2points`` の線に対する点群のばらつき
(1 点ずつ)。

$$h = \frac{\sqrt{c_{x}^{2} + c_{y}^{2} + c_{z}^{2}}}{\sqrt{d_{x}^{2} + d_{y}^{2} + d_{z}^{2}}}$$

h = `return` · c_x = `cross(p - line_pt, d)[0]` · c_y = `cross(p - line_pt, d)[1]` · c_z = `cross(p - line_pt, d)[2]` · d_x = `d[0]` · d_y = `d[1]` · d_z = `d[2]`


## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [geometry_metrology](../../../../examples_3d/geometry_metrology.py) — `py -3.11 examples_3d/geometry_metrology.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

[vol_gaussian_psf](../restoration/vol_gaussian_psf.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fresnel_reflectance](../optics/fresnel_reflectance.md) · [snell_angle](../optics/snell_angle.md)

## 同カテゴリ(`geometry`)

[line_from_2points](line_from_2points.md) · [plane_from_3points](plane_from_3points.md) · [angle_3points](angle_3points.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_plane](distance_point_plane.md) · [distance_line_line](distance_line_line.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
