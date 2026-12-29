---
op: group_label_convert
dim: shape2d
category: group
in: labels
out: labels
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# group_label_convert — SHAPE2D `group` op

- **データ種**: `labels` → `labels`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_label_convert(labels: 'Any', to: 'str' = 'cloud') -> 'np.ndarray'` (実装を直接呼ぶなら `import grouping; grouping.group_label_convert(labels: 'Any', to: 'str' = 'cloud') -> 'np.ndarray'`、台帳から引くなら `opsshape2d.get("group_label_convert")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Change the numbering of groups between label images (0 is none) and point clouds (-1 is none).

The ``group_`` functions and label images count groups from 1 and use 0 for none. ``euclidean_cluster``,
``region_growing``, ``plane_segmentation`` and the ``label`` of a cloud count from 0 and use -1 for none. Read in the wrong form, the stray
points become a group, or the first group is lost. All numbers move by one, and the way back gives the same numbers.

Parameters
----------
labels : array of int
    Group numbers, of any shape. An empty input (``labels`` with no numbers) returns an empty array
    (reason: a cloud may be empty).
to : str
    ``"cloud"``: from 0 / 1.. to -1 / 0.. . ``"image"``: from -1 / 0.. to 0 / 1.. .

Returns
-------
array of int32
    The same groups with the other numbers.

Examples
--------
    >>> group_label_convert([0, 1, 2], "cloud").tolist(), group_label_convert([-1, 0, 1], "image").tolist()
    ([-1, 0, 1], [0, 1, 2])

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`labels` を入力に取れる)

[group_labelimage](group_labelimage.md)

## 同カテゴリ(`group`)

[group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_assign](group_assign.md) · [group_pixels](group_pixels.md) · [group_labelimage](group_labelimage.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
