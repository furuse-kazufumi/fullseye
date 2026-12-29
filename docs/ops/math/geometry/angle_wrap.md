---
op: angle_wrap
dim: math
category: geometry
in: signal
out: signal
gpu: なし
examples: [click_select_region]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# angle_wrap — MATH `geometry` op

- **データ種**: `signal` → `signal`
- **呼び出し**: `import fullseye as fs; fs.ledger.angle_wrap(angle, ref: 'float' = 0.0, period: 'float | None' = None, unit: 'str' = 'deg')` (実装を直接呼ぶなら `import geompred; geompred.angle_wrap(angle, ref: 'float' = 0.0, period: 'float | None' = None, unit: 'str' = 'deg')`、台帳から引くなら `opsmath.get("angle_wrap")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Bring angles into the range of half a turn on either side of a reference angle.

The result differs from the input by whole turns only and lies in ``[ref - period/2, ref + period/2)``: **the lower limit
belongs to the range, the upper one does not**, so with ``ref=0`` both 180 and -180 give -180. An angle that is already in
the range comes back unchanged.

Parameters
----------
angle : float or array_like
    One angle, an array of any shape or a column of a table.
ref : float or array_like
    The reference, the middle of the range; an array is matched to *angle* element by element.
period : float, optional
    What counts as the same direction, in *unit*. Left out: one full turn (360 degrees). For a line or the main axis of an
    ellipse, which has no front end, give 180 (pi in radians): the range is then 90 on either side.
unit : str
    ``"deg"`` or ``"rad"``, for *angle*, *ref*, *period* and the result.

Returns
-------
float or ndarray
    A ``float`` for one angle, otherwise a float64 array. NaN and infinity are refused.
    Empty input (``angle`` with 0 elements) returns an empty array (reason: a column of a table may have no rows).

The signed shortest way from angle *a* to angle *b* is ``angle_wrap(b - a)``: from 350 to 10 degrees it is 20, not -340.
Added up from corner to corner of a polygon as seen from a point, these differences give ±360 inside and 0 outside;
:func:`points_in_polygon` answers that without angles.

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
