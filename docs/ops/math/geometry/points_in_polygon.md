---
op: points_in_polygon
dim: math
category: geometry
in: pairs × pairs
out: signal
gpu: なし
examples: [click_select_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# points_in_polygon — MATH `geometry` op

- **データ種**: `pairs × pairs` → `signal`
- **呼び出し**: `import fullseye as fs; fs.ledger.points_in_polygon(points_xy, polygon_xy, rule: 'str' = 'evenodd', tol: 'float' = 0.0)` (実装を直接呼ぶなら `import geompred; geompred.points_in_polygon(points_xy, polygon_xy, rule: 'str' = 'evenodd', tol: 'float' = 0.0)`、台帳から引くなら `opsmath.get("points_in_polygon")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Tell for each point whether it lies inside a polygon (+1), on its border (0) or outside (-1).

Works for concave outlines, holes, several outlines and outlines that cross themselves. The direction in which the corners
are listed does not matter for one outline. The sign of every side test is exact, so a point on an edge is never pushed to
one side by rounding.

Parameters
----------
points_xy : array_like
    One point ``(x, y)`` or many ``(N, 2)``. **x is the column and y the row** of an image; the centre of the pixel in column 3
    and row 5 is ``(3, 5)``. The point that a person clicked in a window (``marked=x,y``) goes in as it is.
polygon_xy : array_like
    Corners ``(M, 2)`` as ``(x, y)``, closed by itself. A list of such arrays is one shape of several outlines: with
    ``"evenodd"`` an outline inside another one is a hole. A contour (``{"cs": ...}``, points as row, column) is accepted too.
rule : str
    ``"evenodd"``: inside when a ray from the point meets the outline an odd number of times. ``"winding"``: inside when the
    outline runs around the point at least once. They differ where an outline crosses or covers itself: the middle of a
    five-pointed star is outside by the first and inside by the second. With ``"winding"`` a hole must run the other way round.
tol : float
    Width of the border: points no farther than this from an edge answer 0. ``0`` means exactly on the edge.

Returns
-------
int or ndarray
    +1, 0 or -1; an ``int`` for one point, an integer array ``(N,)`` for many. ``result >= 0`` counts the border as inside.
    Empty input (``points_xy`` with 0 points) returns an empty array (reason: no point was asked about).

The same answer comes from adding up the angles from corner to corner as seen from the point, each brought to ±180 degrees
with :func:`angle_wrap`: ±360 inside, 0 outside. This op needs no angles and is therefore faster and exact.
To choose the polygons inside a rectangle use :func:`polygon_select_in`.
To choose one of several polygons with a click use :func:`polygon_select_at`; for a label image or a mask
``blob_select_at`` and ``region_select_at``.

## ファミリ共通の入力契約(fail-closed)

mathops の全 op は入力を検証してから計算する(黙って通さない):

- **complex 入力は `ValueError`** — float64 への強制変換は虚部を黙って捨てる(numpy は ComplexWarning だけ出して「もっともらしく間違った」実数を返す)。`.real`/`.imag`/`abs()` を明示するか、複素対応の complexops を使う。
- **masked array(masked 要素あり)は `ValueError`** — マスクを剥がして下の生値を使う暗黙変換を拒否。埋める/落とすを明示する。
- **NaN/Inf は全入力で `ValueError`**(件数を明示して拒否 — 結果全体に伝播するため)。
- **形状は厳格**: 1-D と 2-D を暗黙昇格・ブロードキャストしない(vector 枠に matrix、matrix 枠に vector は `ValueError`。reshape を明示する)。
- **サイズ上限**: 行列を取る op と `stat_histogram` の bins は `mathops.MAX_ELEMENTS`(2^26 ≈ 6700 万要素)超で `ValueError`。

## 詳しい使い方ガイド

- [math_metrology ファミリ ガイド](../guides/math_metrology.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [click_select_region](../../../../examples/click_select_region.py) — `py -3.11 examples/click_select_region.py`

## 型が繋がる次の op(`signal` を入力に取れる)

[mat_solve](../linalg/mat_solve.md) · [mat_lstsq](../linalg/mat_lstsq.md) · [stat_describe](../stats/stat_describe.md) · [stat_histogram](../stats/stat_histogram.md) · [stat_zscore](../stats/stat_zscore.md) · [interp_linear](../interp_poly/interp_linear.md) · [interp_cubic](../interp_poly/interp_cubic.md) · [interp_scattered](../interp_poly/interp_scattered.md)

## 同カテゴリ(`geometry`)

[mesh_euler_characteristic](mesh_euler_characteristic.md) · [angle_defect](angle_defect.md) · [delaunay_triangulate](delaunay_triangulate.md) · [geodesic_heat](geodesic_heat.md) · [geodesic_heat_grid](geodesic_heat_grid.md) · [mesh_torus](mesh_torus.md) · [nurbs_curve](nurbs_curve.md) · [nurbs_circle](nurbs_circle.md)

---
*Provenance: geompred.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
