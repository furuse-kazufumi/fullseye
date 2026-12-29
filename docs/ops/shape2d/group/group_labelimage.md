---
op: group_labelimage
dim: shape2d
category: group
in: labels2d × labels
out: labels2d
gpu: なし
examples: [group_parts]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# group_labelimage — SHAPE2D `group` op

- **データ種**: `labels2d × labels` → `labels2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_labelimage(labels: 'Any', groups: 'Any', *, ids: 'Optional[Sequence[int]]' = None) -> 'np.ndarray'` (実装を直接呼ぶなら `import grouping; grouping.group_labelimage(labels: 'Any', groups: 'Any', *, ids: 'Optional[Sequence[int]]' = None) -> 'np.ndarray'`、台帳から引くなら `opsshape2d.get("group_labelimage")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Paint the groups of regions back into the picture: a label image with one number per group.

Parameters
----------
labels : array (H, W) of int
    The label image the regions came from. 0 is the background.
groups : dict or array
    The answer of a ``group_`` function (one row per region), or one group number per region.
ids : array, optional
    The label of the region in each row, as ``blob_features(...)["label"]``. Left out, the rows are the labels that
    occur, in ascending order.

Returns
-------
array (H, W) of int32
    The group number at every pixel; 0 in the background and in regions without a group or a row. Regions of one group
    now share a number; ``labels`` still has the old ones. An empty input (``labels`` without pixels) returns an empty
    picture (reason: there is nothing to paint).

Examples
--------
    >>> import numpy as np
    >>> group_labelimage(np.array([[1, 0, 2], [3, 0, 9]]), [5, 6, 5], ids=[1, 2, 3]).tolist()
    [[5, 0, 6], [5, 0, 0]]

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [group_parts](../../../../examples/group_parts.py) — `py -3.11 examples/group_parts.py`

## 型が繋がる次の op(`labels2d` を入力に取れる)

—

## 同カテゴリ(`group`)

[group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_assign](group_assign.md) · [group_pixels](group_pixels.md) · [group_label_convert](group_label_convert.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
