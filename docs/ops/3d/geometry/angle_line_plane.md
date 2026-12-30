---
op: angle_line_plane
dim: 3d
category: geometry
in: primitive
out: measurement
gpu: なし
examples: [geometry_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# angle_line_plane — 3D `geometry` op

- **データ種**: `primitive` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.angle_line_plane(d, n)` (実装を直接呼ぶなら `import match3d; match3d.angle_line_plane(d, n)`、台帳から引くなら `ops3d.get("angle_line_plane")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

直線(方向 d)と平面(法線 n)のなす角(度)。

``90 − arccos(|d̂·n̂|)`` を度で返す(float)。値は **[0, 90]**、0 = 直線が平面に平行、90 = 垂直。
``d``, ``n`` は数値の 2 または 3 ベクトル(長さは問わない)、次元の混在は ValueError。零ベクトル
は 0 が返り知らせを出す。 A zero direction or normal triggers a warning and returns zero.
用途: 穴軸と基準面の直角度、``intersect_line_plane`` の前の平行判定(0 に近いと交点が遠くへ
飛ぶ)。

$$\varphi = \arcsin \frac{\left| s \right|}{a b}$$

φ = `return` [deg] · s = `dot(d, n)` · a = `norm(d)` · b = `norm(n)`


## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [geometry_metrology](../../../../examples_3d/geometry_metrology.py) — `py -3.11 examples_3d/geometry_metrology.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

[vol_gaussian_psf](../restoration/vol_gaussian_psf.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fresnel_reflectance](../optics/fresnel_reflectance.md) · [snell_angle](../optics/snell_angle.md)

## 同カテゴリ(`geometry`)

[line_from_2points](line_from_2points.md) · [plane_from_3points](plane_from_3points.md) · [angle_3points](angle_3points.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [distance_point_plane](distance_point_plane.md) · [distance_point_line](distance_point_line.md) · [distance_line_line](distance_line_line.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
