---
op: smallest_box3_axis
dim: 3d
category: geometry
in: points
out: primitive
gpu: なし
examples: [oriented_bounding_box]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# smallest_box3_axis — 3D `geometry` op

- **データ種**: `points` → `primitive`
- **呼び出し**: `import fullseye as fs; fs.ledger.smallest_box3_axis(points) -> 'dict'` (実装を直接呼ぶなら `import measure3d; measure3d.smallest_box3_axis(points) -> 'dict'`、台帳から引くなら `ops3d.get("smallest_box3_axis")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Axis-aligned bounding box (the 3-D ``smallest_rectangle1``).

Returns the ``min`` / ``max`` corners and ``center`` in ``(depth, row, col)``, the full
``size`` (depth, row, col edge lengths), and the enclosed ``volume``. This is
the honest null baseline that ``smallest_box3`` beats on any rotated object.
Raises ``ValueError`` on empty input.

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
