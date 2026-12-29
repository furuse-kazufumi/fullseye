---
op: group_pixels
dim: shape2d
category: group
in: rgbimage
out: labels2d
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# group_pixels — SHAPE2D `group` op

- **データ種**: `rgbimage` → `labels2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_pixels(image: 'Any', k: 'int', *, colors: 'str' = 'lab', position: 'float' = 0.0, mask: 'Any' = None, starts: 'int' = 5, seed: 'int' = 0) -> 'np.ndarray'` (実装を直接呼ぶなら `import grouping; grouping.group_pixels(image: 'Any', k: 'int', *, colors: 'str' = 'lab', position: 'float' = 0.0, mask: 'Any' = None, starts: 'int' = 5, seed: 'int' = 0) -> 'np.ndarray'`、台帳から引くなら `opsshape2d.get("group_pixels")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Put the pixels of a picture into k groups of similar colour, as a label image (k-means).

Parts of one colour get one number, wherever they are; ``blob_label`` of one group separates them. Shading and shine
change the colour, so a dark side can become a group of its own.

Parameters
----------
image : array (H, W, 3) or (H, W)
    Colour (0..1 or whole numbers) or grey. An empty input (no pixels) is refused with ValueError.
k : int
    Number of groups, the background included.
colors : str
    ``"lab"``: L*a*b*, where distance is about how different two colours look. ``"rgb"``: the values as they are. A grey
    picture uses its values.
position : float
    0: colour alone. Larger values hold near pixels together: with 1, the longer side of the picture counts as much as
    the width of the colours.
mask : array (H, W), optional
    Only these pixels are grouped; the others get 0.
starts, seed
    As in ``group_kmeans``.

Returns
-------
array (H, W) of int32
    The group of each pixel, from 1 with the largest first; 0 outside of the mask and where a value is missing.
    For centres and sizes use ``group_kmeans`` on ``image.reshape(-1, 3)``.

Examples
--------
    >>> import numpy as np
    >>> img = np.zeros((4, 4, 3)); img[:, 3] = (1, 0, 0)
    >>> group_pixels(img, 2)[0].tolist()
    [1, 1, 1, 2]

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`labels2d` を入力に取れる)

[group_labelimage](group_labelimage.md)

## 同カテゴリ(`group`)

[group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_mixture](group_mixture.md) · [group_count](group_count.md) · [group_assign](group_assign.md) · [group_labelimage](group_labelimage.md) · [group_label_convert](group_label_convert.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
