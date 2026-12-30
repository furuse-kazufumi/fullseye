---
op: contour_features
dim: shape2d
category: select
in: contour
out: table
gpu: なし
examples: [select_contours_and_lines]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# contour_features — SHAPE2D `select` op

- **データ種**: `contour` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.contour_features(contour: 'dict', names: 'Union[str, Iterable[str], None]' = None, *, spacing: 'float' = 1.0, close_gap: 'float' = 0.0) -> 'dict'` (実装を直接呼ぶなら `import contourfeat; contourfeat.contour_features(contour: 'dict', names: 'Union[str, Iterable[str], None]' = None, *, spacing: 'float' = 1.0, close_gap: 'float' = 0.0) -> 'dict'`、台帳から引くなら `opsshape2d.get("contour_features")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure every contour of an XLD contour list: a table with one value per contour for each feature name.

Parameters
----------
contour : dict
    XLD contours ``{"shape": (H, W), "cs": [(N, 2) arrays of (row, col), ...]}``, for example from
    ``threshold_sub_pix`` or ``gen_contour_region_xld``. Row ``k`` of the table is ``cs[k]``.
names : str or list of str, optional
    The features wanted (default: all). :data:`CONTOUR_ITEMS` lists them with unit, range and meaning. Only what
    is asked for is computed.
spacing : float
    Size of a pixel. Lengths are multiplied by it and areas by its square; positions stay pixel coordinates.
close_gap : float
    A contour whose ends are at most this far apart (in pixels) counts as closed. With the default 0 the last
    point has to repeat the first one, which is how the contour ops store a closed contour.

Returns
-------
dict
    Name → array with one entry per contour. A value that does not exist is ``nan``: an open contour has no area,
    an exact circle has no direction. The outline of a disc or a square on a pixel grid can still have an angle that
    comes only from the pixels; do not use it when the two axes are almost equally long. ``closed`` and ``crosses_itself`` are yes/no, ``points`` is a whole number.
    No contours in ``cs`` give an empty table.

Examples
--------
    >>> square = {"shape": (50, 50), "cs": [[(10, 10), (10, 30), (20, 30), (20, 10), (10, 10)], [(0, 0), (3, 4)]]}
    >>> t = contour_features(square, ["length", "area", "closed"])
    >>> t["length"].tolist(), t["area"].tolist(), t["closed"].tolist()
    ([60.0, 5.0], [200.0, nan], [True, False])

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

[contour_select](contour_select.md) · [line_features](line_features.md) · [line_select](line_select.md) · [line_parallel_pairs](line_parallel_pairs.md) · [select_rows](select_rows.md)

---
*Provenance: contourfeat.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
