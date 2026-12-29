---
op: line_features
dim: shape2d
category: select
in: matrix
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# line_features — SHAPE2D `select` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.line_features(segments: 'Any', names: 'Union[str, Iterable[str], None]' = None, *, spacing: 'float' = 1.0) -> 'dict'` (実装を直接呼ぶなら `import contourfeat; contourfeat.line_features(segments: 'Any', names: 'Union[str, Iterable[str], None]' = None, *, spacing: 'float' = 1.0) -> 'dict'`、台帳から引くなら `opsshape2d.get("line_features")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure straight line segments: length, middle, direction and distance from the origin, one value per segment.

Parameters
----------
segments : array (N, 4)
    One segment per row: ``(row1, col1, row2, col2)``. The answer of :func:`line_select` is taken as well.
names : str or list of str, optional
    The features wanted (default: all), see :data:`LINE_ITEMS`.
spacing : float
    Size of a pixel, for ``length`` and ``origin_distance``.

Returns
-------
dict
    Name → array with one entry per segment. A segment of length 0 has no direction (``nan``).
    An empty input (``segments`` with no rows) returns an empty table
    (reason: an image without any is an ordinary case).

Examples
--------
    >>> t = line_features([(0, 0, 3, 4), (10, 5, 10, 25)], ["length", "angle_deg"])
    >>> t["length"].tolist(), t["angle_deg"].round(2).tolist()
    ([5.0, 20.0], [-36.87, 0.0])

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](select_rows.md) · [group_kmeans](../group/group_kmeans.md) · [group_density](../group/group_density.md) · [group_mixture](../group/group_mixture.md) · [group_count](../group/group_count.md) · [group_assign](../group/group_assign.md)

## 同カテゴリ(`select`)

[contour_features](contour_features.md) · [contour_select](contour_select.md) · [line_select](line_select.md) · [line_parallel_pairs](line_parallel_pairs.md) · [select_rows](select_rows.md)

---
*Provenance: contourfeat.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
