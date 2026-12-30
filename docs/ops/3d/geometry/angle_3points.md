---
op: angle_3points
dim: 3d
category: geometry
in: points
out: measurement
gpu: なし
examples: [geometry_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# angle_3points — 3D `geometry` op

- **データ種**: `points` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.angle_3points(a, b, c)` (実装を直接呼ぶなら `import match3d; match3d.angle_3points(a, b, c)`、台帳から引くなら `ops3d.get("angle_3points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

3 点のなす角(頂点 b、度)。∠ABC。

``arccos(û·v̂)``(``u = a − b``, ``v = c − b``)を度で返す(float)。値は **[0, 180]** で符号は
無い(2-D でも回転の向きは区別しない)。引数は数値の 2 または 3 ベクトル、次元の混在は
ValueError。``a == b`` か ``c == b`` だと 90 を返し知らせを出す。
If either arm has zero length, warn and return 90 degrees.
内積は [−1,1] に clip するので数値誤差で NaN にはならない。
用途: 曲げ角・関節角の計測、``fit_line_3d`` で得た 2 直線の交点まわりの角度。

$$\varphi = \arccos \frac{s}{l_{1} l_{2}}$$

φ = `return` [deg] · s = `dot(a - b, c - b)` · l_1 = `norm(a - b)` · l_2 = `norm(c - b)`


## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [geometry_metrology](../../../../examples_3d/geometry_metrology.py) — `py -3.11 examples_3d/geometry_metrology.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

[vol_gaussian_psf](../restoration/vol_gaussian_psf.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fresnel_reflectance](../optics/fresnel_reflectance.md) · [snell_angle](../optics/snell_angle.md)

## 同カテゴリ(`geometry`)

[line_from_2points](line_from_2points.md) · [plane_from_3points](plane_from_3points.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_plane](distance_point_plane.md) · [distance_point_line](distance_point_line.md) · [distance_line_line](distance_line_line.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
