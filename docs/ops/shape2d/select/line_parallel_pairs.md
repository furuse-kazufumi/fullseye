---
op: line_parallel_pairs
dim: shape2d
category: select
in: matrix
out: table
gpu: なし
examples: [select_contours_and_lines]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# line_parallel_pairs — SHAPE2D `select` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.line_parallel_pairs(segments: 'Any', max_angle: 'float' = 2.0, *, spacing: 'float' = 1.0) -> 'dict'` (実装を直接呼ぶなら `import contourfeat; contourfeat.line_parallel_pairs(segments: 'Any', max_angle: 'float' = 2.0, *, spacing: 'float' = 1.0) -> 'dict'`、台帳から引くなら `opsshape2d.get("line_parallel_pairs")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The pairs of parallel line segments, with their distance and how far they lie side by side.

Parameters
----------
segments : array (N, 4)
    One segment per row: ``(row1, col1, row2, col2)``; or the answer of :func:`line_select`.
max_angle : float
    Largest angle between the two, in degrees (0 to 90).
spacing : float
    Size of a pixel, for ``distance``.

Returns
-------
dict
    A table with one entry per pair: ``first`` and ``second`` (row numbers of ``segments``, first < second),
    ``angle_deg`` between them (0 to 90), ``distance`` across (measured in the middle of the stretch where they lie
    side by side, or of the gap between them), ``overlap`` (the share of the shorter one that lies beside the
    other, 0 to 1) and ``length_ratio`` (shorter / longer). ``selectcond.select_rows`` selects from it, for
    example ``"distance in [8, 12] and overlap > 0.5"``. Segments of length 0 take no part.
    An empty input (``segments`` with no rows) returns an empty table
    (reason: an image without any is an ordinary case).

Examples
--------
    >>> t = line_parallel_pairs([(0, 0, 0, 40), (10, 20, 10, 60), (0, 0, 30, 0)])
    >>> t["first"].tolist(), t["second"].tolist(), t["distance"].tolist(), t["overlap"].tolist()
    ([0], [1], [10.0], [0.5])

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [select_contours_and_lines](../../../../examples/select_contours_and_lines.py) — `py -3.11 examples/select_contours_and_lines.py`

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](select_rows.md) · [group_kmeans](../group/group_kmeans.md) · [group_density](../group/group_density.md) · [group_mixture](../group/group_mixture.md) · [group_count](../group/group_count.md) · [group_assign](../group/group_assign.md)

## 同カテゴリ(`select`)

[contour_features](contour_features.md) · [contour_select](contour_select.md) · [line_features](line_features.md) · [line_select](line_select.md) · [select_rows](select_rows.md)

---
*Provenance: contourfeat.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
