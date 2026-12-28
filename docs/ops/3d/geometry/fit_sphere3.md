---
op: fit_sphere3
dim: 3d
category: geometry
in: points
out: primitive
gpu: なし
examples: [primitive_fitting_3d, roi_domain_boundary]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# fit_sphere3 — 3D `geometry` op

- **データ種**: `points` → `primitive`
- **呼び出し**: `import fullseye as fs; fs.ledger.fit_sphere3(points) -> 'dict'` (実装を直接呼ぶなら `import measure3d; measure3d.fit_sphere3(points) -> 'dict'`、台帳から引くなら `ops3d.get("fit_sphere3")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Geometric least-squares sphere fit to ``(depth, row, col)`` points.

The algebraic (Kåsa) solution of ``|P|^2 = 2 P·c + (r^2 - |c|^2)`` is refined to the
smallest sum of squared radial distances, which keeps the radius right when the points
cover only a cap of the sphere. Exact for points on a sphere. Like every least-squares
fit it follows outliers (``ransac_sphere`` does not). Returns
``center`` (``cd/cr/cc``), radius ``r``, and the RMS radial residual. Raises
``ValueError`` on < 4 points or a coplanar set (no finite sphere).

$$s = \sqrt{\frac{S}{n}}$$

s = `rms` · S = `sum((sqrt(sum((points - return['center'])**2, axis=1)) - return['r'])**2)` · n = `len(points)`

教科書の形(この op の計算とは違う):

$$s = \sqrt{\frac{S}{n - 4}}$$


## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [primitive_fitting_3d](../../../../examples_3d/primitive_fitting_3d.py) — `py -3.11 examples_3d/primitive_fitting_3d.py`
- [roi_domain_boundary](../../../../examples_3d/roi_domain_boundary.py) — `py -3.11 examples_3d/roi_domain_boundary.py`

## 型が繋がる次の op(`primitive` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_plane](distance_point_plane.md) · [distance_point_line](distance_point_line.md) · [distance_line_line](distance_line_line.md) · [distance_segment_segment](distance_segment_segment.md)

## 同カテゴリ(`geometry`)

[line_from_2points](line_from_2points.md) · [plane_from_3points](plane_from_3points.md) · [angle_3points](angle_3points.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_plane](distance_point_plane.md) · [distance_point_line](distance_point_line.md)

---
*Provenance: measure3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
