---
op: region_select_in
dim: blob
category: select
in: mask
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# region_select_in — BLOB `select` op

- **データ種**: `mask` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.region_select_in(region: 'Any', area: 'Any', how: 'str' = 'inside', connectivity: 'int' = 8) -> 'dict'` (実装を直接呼ぶなら `import blob2d; blob2d.region_select_in(region: 'Any', area: 'Any', how: 'str' = 'inside', connectivity: 'int' = 8) -> 'dict'`、台帳から引くなら `opsblob.get("region_select_in")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Choose the regions that lie in a rectangle, or that it touches, from a mask or a list of regions that may overlap.

The pixels themselves are compared, not the box around a region: a rectangle in the empty corner of an L touches nothing.

Parameters
----------
region : ndarray, list or realrun.RunFamily
    As for :func:`region_select_at`: one mask, taken apart into its connected parts, or a list whose places, from 1, are the numbers.
area : array_like
    ``(x, y, width, height)`` in whole pixels, as in ``marked=x,y,width,height`` of a window; with a width or height of 0 it
    holds nothing. Or two opposite corners ``[(x, y), (x, y)]``, in any order, or an outline ``(N, 2)`` with at least 3
    corners: these take the pixels whose centre lies in them or on their border. It may reach beyond the picture.
how : str
    ``"inside"``: every pixel of the object lies in the area. ``"touch"``: at least one does; so it is when the area lies
    completely within the object.
connectivity : int
    For one mask. 8: pixels that touch at a corner belong together; 4: only along an edge.

Returns
-------
dict
    ``found``; ``labels`` and ``chosen``, the same list of numbers in rising order, ready for ``blob_features(..., only=...)``;
    ``mask``, a bool image of all of them.

``select_shape`` compares one feature with limits and does not look at a place in the picture.

## 詳しい使い方ガイド

- [blob_analysis ファミリ ガイド](../guides/blob_analysis.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`select`)

[blob_select](blob_select.md) · [blob_select_largest](blob_select_largest.md) · [blob_select_at](blob_select_at.md) · [region_select_at](region_select_at.md) · [blob_select_in](blob_select_in.md) · [object_select](object_select.md) · [object_suggest](object_suggest.md)

---
*Provenance: blob2d.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
