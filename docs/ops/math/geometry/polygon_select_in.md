---
op: polygon_select_in
dim: math
category: geometry
in: pairs
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# polygon_select_in — MATH `geometry` op

- **データ種**: `pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.polygon_select_in(polygons_xy, area, how: 'str' = 'inside', rule: 'str' = 'evenodd') -> 'dict'` (実装を直接呼ぶなら `import geompred; geompred.polygon_select_in(polygons_xy, area, how: 'str' = 'inside', rule: 'str' = 'evenodd') -> 'dict'`、台帳から引くなら `opsmath.get("polygon_select_in")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Choose the polygons that lie in a rectangle, for example the one a person dragged, or that it touches.

The real shapes are compared, not the boxes around them: a rectangle in the empty corner of an L touches nothing.

Parameters
----------
polygons_xy : list
    As for :func:`polygon_select_at`; they may overlap.
area : array_like
    ``(x, y, width, height)`` in whole pixels, as in ``marked=x,y,width,height`` of a window: it reaches half a pixel beyond the
    centres of its outer pixels, and with a width or height of 0 it holds nothing. Or two opposite corners
    ``[(x, y), (x, y)]``, in any order; the same number twice makes a line or a point. Or an outline ``(N, 2)`` with at
    least 3 corners. It may reach beyond the picture.
how : str
    ``"inside"``: the whole polygon lies in the area. ``"touch"``: they share at least one point; so does an area that lies
    completely within the polygon, but not one in its hole. The border belongs to both.
rule : str
    ``"evenodd"`` or ``"winding"`` for the polygons, see :func:`points_in_polygon`.

Returns
-------
dict
    ``found``; ``indices`` and ``chosen``, the same list of places in the list (from 0), in rising order; ``polygons``, the
    chosen ones as they were given.
    Empty input (``polygons_xy`` with 0 polygons) returns ``found=False`` (reason: nothing lies in the area).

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

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[dynsys_poincare_section](../dynsys/dynsys_poincare_section.md) · [dwt_inverse](../transform/dwt_inverse.md) · [chebyshev_eval_nd](../numerics/chebyshev_eval_nd.md)

## 同カテゴリ(`geometry`)

[mesh_euler_characteristic](mesh_euler_characteristic.md) · [angle_defect](angle_defect.md) · [delaunay_triangulate](delaunay_triangulate.md) · [geodesic_heat](geodesic_heat.md) · [geodesic_heat_grid](geodesic_heat_grid.md) · [mesh_torus](mesh_torus.md) · [nurbs_curve](nurbs_curve.md) · [nurbs_circle](nurbs_circle.md)

---
*Provenance: geompred.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
