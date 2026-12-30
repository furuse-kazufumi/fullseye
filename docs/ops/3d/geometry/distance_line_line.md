---
op: distance_line_line
dim: 3d
category: geometry
in: primitive
out: measurement
gpu: なし
examples: [geometry_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# distance_line_line — 3D `geometry` op

- **データ種**: `primitive` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.distance_line_line(p1, d1, p2, d2)` (実装を直接呼ぶなら `import match3d; match3d.distance_line_line(p1, d1, p2, d2)`、台帳から引くなら `ops3d.get("distance_line_line")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

2 直線間距離(ねじれの位置=skew も可)。平行なら点-線距離に退避。

★これは**無限直線**の距離。手足・ロボットのリンク・配管のような**有限線分**に
使うと、離れているのに 0 が返ることがある(実測: (0,0,0)-(1,0,0) と
(5,0,0)-(6,0,0) で 0.0、真値 4.0)。線分どうしは
:func:`distance_segment_segment` を使うこと —— 安全距離の判定でここを取り違えると
**危険を過小評価する**側に外れる。

3-D では ``n = d̂1 × d̂2`` を取り、``|n| < 1e-9``(平行扱い)なら ``distance_point_line(p2, p1, d1)``、それ
以外は ``|(p2 − p1)·n̂|``(共通垂線の長さ)を float で返す。交わる直線では 0。
``p1, d1, p2, d2`` は数値の 2 または 3 ベクトル、次元の混在は ValueError。
2-D でも同じ幅で平行とみなして点と直線の距離を返す。それ以外は交わるため距離は 0。
In 2-D the same limit decides: parallel directions give the point-to-line distance, other lines meet and give zero.
単位は入力座標の単位。
零方向では直線が決まらない。1.4.x では知らせを出し、以前と同じ代わりの値を返す。
A zero direction triggers a warning. In 1.4.x a zero first direction returns the
point-to-point distance. A zero second direction returns the distance from p2 to the first line.
用途: 2 本の軸(``fit_line_3d``)の同軸度、穴ピッチ。

$$h = \frac{\left| s \right|}{c}$$

この式が成り立つのは次の時だけ: `not parallel(d1, d2)`

h = `return` · s = `dot(p2 - p1, cross(d1, d2))` · c = `norm(cross(d1, d2))`


$$h = \frac{a}{l}$$

この式が成り立つのは次の時だけ: `parallel(d1, d2)`

h = `return` · a = `norm(cross(p2 - p1, d1))` · l = `norm(d1)`

- `parallel`: 2 つの向きのなす角の正弦が 1e-9 より小さい

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [geometry_metrology](../../../../examples_3d/geometry_metrology.py) — `py -3.11 examples_3d/geometry_metrology.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

[vol_gaussian_psf](../restoration/vol_gaussian_psf.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fresnel_reflectance](../optics/fresnel_reflectance.md) · [snell_angle](../optics/snell_angle.md)

## 同カテゴリ(`geometry`)

[line_from_2points](line_from_2points.md) · [plane_from_3points](plane_from_3points.md) · [angle_3points](angle_3points.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_plane](distance_point_plane.md) · [distance_point_line](distance_point_line.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
