---
op: plane_frame
dim: planeconv
category: frame
in: points
out: table
gpu: なし
examples: [section_dimensions]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# plane_frame — PLANECONV `frame` op

- **データ種**: `points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.plane_frame(points=None, *, point=None, normal=None, x_axis=None, toward=None, inlier_tol=None) -> 'dict'` (実装を直接呼ぶなら `import planeconv; planeconv.plane_frame(points=None, *, point=None, normal=None, x_axis=None, toward=None, inlier_tol=None) -> 'dict'`、台帳から引くなら `opsplaneconv.get("plane_frame")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平面とその上の座標軸を決める(点群に当てはめるか、点と法線を渡す)。

``points`` (N,3) に最小二乗で当てはめるか、``point`` と ``normal`` を渡す。どちらか片方。``inlier_tol`` [点群の単位] を渡すと、
RANSAC で平面を探し、そこからこの距離までの点だけで当てはめ直す(:func:`ransac3d.ransac_plane`)。

法線の向き: ``toward`` (3,) を渡すとその点の側(カメラの位置など)。渡さなければ、当てはめた法線は一番大きい成分が正になる
向き、渡した ``normal`` はそのまま。平面の x の向き: ``x_axis`` (3,) を平面に落とした向き。渡さなければ世界の x
(平面とほぼ垂直なら世界の y)を落とした向き。点の並びや散らばり方では決めないので、点が少し変わっても回らない。

返り値: ``origin``(当てはめた時は重心)・``axes`` (3,3)(行 = x, y, 法線)・``rms``(平面からのずれ、当てはめない時は None)・
``inliers``(使った点の番号、当てはめない時は None)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [section_dimensions](../../../../examples/section_dimensions.py) — `py -3.11 examples/section_dimensions.py`

## 型が繋がる次の op(`table` を入力に取れる)

[plane_points_to_xy](plane_points_to_xy.md) · [plane_xy_to_points](plane_xy_to_points.md) · [plane_polygon_to_region](../outline/plane_polygon_to_region.md) · [plane_polygon_to_points](../outline/plane_polygon_to_points.md)

## 同カテゴリ(`frame`)

[plane_points_to_xy](plane_points_to_xy.md) · [plane_xy_to_points](plane_xy_to_points.md)

---
*Provenance: planeconv.py — PLANECONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
