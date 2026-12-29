---
op: polygon_select_at
dim: math
category: geometry
in: pairs
out: table
gpu: なし
examples: [click_select_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# polygon_select_at — MATH `geometry` op

- **データ種**: `pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.polygon_select_at(polygons_xy, *, x: 'float | None' = None, y: 'float | None' = None, row: 'float | None' = None, col: 'float | None' = None, tol: 'float' = 0.0, rule: 'str' = 'evenodd', pick='smallest') -> 'dict'` (実装を直接呼ぶなら `import geompred; geompred.polygon_select_at(polygons_xy, *, x: 'float | None' = None, y: 'float | None' = None, row: 'float | None' = None, col: 'float | None' = None, tol: 'float' = 0.0, rule: 'str' = 'evenodd', pick='smallest') -> 'dict'`、台帳から引くなら `opsmath.get("polygon_select_at")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Choose the polygon that contains a point, for example the one a person clicked.

When several contain the point, ``indices`` names them all and the smallest one is chosen, which is the inner one of nested
outlines. A point on the border counts as contained. When none contains it the answer is ``found=False``: the nearest one is
not guessed, unless *tol* allows a distance.

Parameters
----------
polygons_xy : list
    Polygons, each ``(N, 2)`` as ``(x, y)`` or a list of outlines (a hole is an outline inside another). A contour
    (``{"cs": [...]}``, points as row, column) counts as one polygon per line of points.
x, y : float, optional
    The point: x = column, y = row, as in ``marked=x,y`` of a window.
row, col : float, optional
    The same point the other way round. Give one pair or the other, always by name, so that they cannot be mixed up.
tol : float
    When no polygon contains the point, polygons whose border is at most this far away count too, the nearest one first.
rule : str
    ``"evenodd"`` or ``"winding"``, see :func:`points_in_polygon`.
pick : str or int
    Which of the matching ones is chosen: ``"smallest"``, ``"largest"``, ``"all"``, or its position in ``indices``, from 1.

Returns
-------
dict
    ``found``; ``indices``, the places in the list (from 0) of all that match, the smallest area first and the lower place
    first among equals (with *tol*: the nearest first); ``chosen``, the list of the picked ones; ``index``, the first of
    them (``None`` when there is none), and ``polygon``, as it was given; its ``distance``, 0 when it contains the point,
    and its ``area``.
    Empty input (``polygons_xy`` with 0 polygons) returns ``found=False`` (reason: nothing contains the point).

``hx_select_xld_point`` answers another question: it takes the point as fractions 0..1 of the image and tests the box around
each contour, not the contour.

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

## 型が繋がる次の op(`table` を入力に取れる)

[dynsys_poincare_section](../dynsys/dynsys_poincare_section.md) · [dwt_inverse](../transform/dwt_inverse.md) · [chebyshev_eval_nd](../numerics/chebyshev_eval_nd.md)

## 同カテゴリ(`geometry`)

[mesh_euler_characteristic](mesh_euler_characteristic.md) · [angle_defect](angle_defect.md) · [delaunay_triangulate](delaunay_triangulate.md) · [geodesic_heat](geodesic_heat.md) · [geodesic_heat_grid](geodesic_heat_grid.md) · [mesh_torus](mesh_torus.md) · [nurbs_curve](nurbs_curve.md) · [nurbs_circle](nurbs_circle.md)

---
*Provenance: geompred.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
