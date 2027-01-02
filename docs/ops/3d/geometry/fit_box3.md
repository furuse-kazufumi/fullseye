---
op: fit_box3
dim: 3d
category: geometry
in: points
out: primitive
gpu: なし
examples: [oriented_bounding_box]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# fit_box3 — 3D `geometry` op

- **データ種**: `points` → `primitive`
- **呼び出し**: `import fullseye as fs; fs.ledger.fit_box3(points) -> 'dict'` (実装を直接呼ぶなら `import measure3d; measure3d.fit_box3(points) -> 'dict'`、台帳から引くなら `ops3d.get("fit_box3")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Oriented box fit by PCA (fast, noise-tolerant; the same construction as ``pcseg.obb``).

Unlike ``pcseg.obb`` it returns the ``measure``-style dict. Axes are the principal
directions of the point spread; extents come from the projected span. Returns
``center`` (``cd/cr/cc``), ``axes`` (3, 3 — unit ROW vectors, depth/row/col
components), sorted half-extents ``l1 >= l2 >= l3``, full ``size``, ``volume``,
``corners`` (8, 3), and the RMS point-to-box-surface distance. For the true
minimum-volume box use ``smallest_box3``. Raises ``ValueError`` on < 4 points
or a degenerate (flat) set. Equal or nearly equal variances leave the PCA frame sensitive to sampling.
分散が等しいか近い軸の向きは、点の配置で変わりうる。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [oriented_bounding_box](../../../../examples_3d/oriented_bounding_box.py) — `py -3.11 examples_3d/oriented_bounding_box.py`

## 型が繋がる次の op(`primitive` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_plane](distance_point_plane.md) · [distance_point_line](distance_point_line.md) · [distance_line_line](distance_line_line.md) · [distance_segment_segment](distance_segment_segment.md)

## 同カテゴリ(`geometry`)

[line_from_2points](line_from_2points.md) · [plane_from_3points](plane_from_3points.md) · [angle_3points](angle_3points.md) · [angle_between_lines](angle_between_lines.md) · [angle_between_planes](angle_between_planes.md) · [angle_line_plane](angle_line_plane.md) · [distance_point_plane](distance_point_plane.md) · [distance_point_line](distance_point_line.md)

---
*Provenance: measure3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
