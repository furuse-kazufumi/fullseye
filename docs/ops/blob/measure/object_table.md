---
op: object_table
dim: blob
category: measure
in: labels2d
out: table
gpu: なし
examples: [bridges_to_other_tools, learn_good_bad, mt_good_bad, object_table_select]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# object_table — BLOB `measure` op

- **データ種**: `labels2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.object_table(regions: 'Any', image: 'Any' = None, features: 'str | list[str] | None' = None, spacing: 'Any' = None, only: 'Any' = None, sort: 'str | None' = None, pattern: 'Any' = None, *, full_scale: 'float | None' = None) -> 'dict'` (実装を直接呼ぶなら `import objtable; objtable.object_table(regions: 'Any', image: 'Any' = None, features: 'str | list[str] | None' = None, spacing: 'Any' = None, only: 'Any' = None, sort: 'str | None' = None, pattern: 'Any' = None, *, full_scale: 'float | None' = None) -> 'dict'`、台帳から引くなら `opsblob.get("object_table")`)
- **名前付き選択肢**  `full_scale`. 格納画素値の上限を指定する。部品ごとの平均と合計は object_table で測る。
  `fullseye.apply(image, "object_table", params={...})` · `{"op": "object_table", "params": {...}}` · `--params`
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure every region of a picture or a volume: one row per region, one column per item, from area to texture.

Region features as in HALCON's ``region_features`` and scikit-image's ``regionprops``, for all regions at once.

Parameters
----------
regions : array_like
    A label image (2-D whole numbers, 0 = background), a label volume (3-D), or regions that may overlap: a list of masks,
    an ``(N, H, W)`` bool array or a ``realrun.RunFamily``. The number of a region is its label, or its place in the list from 1.
    Floating-point labels must be finite, exactly whole, nonnegative and within the int32 range.
    A float array containing only 0 and 1, such as a threshold result, is a mask. Label it with ``blob_label``
    for an image or ``vol_label`` for a volume. To measure an entire mask as one region, pass ``[mask]``.
    浮動小数点のラベルは、int32 の範囲の有限な非負整数値に限る。0 と 1 だけの浮動小数点配列はマスク。
    画像は ``blob_label``、体積は ``vol_label`` でラベル付けする。全体を一領域として測るには ``[mask]`` を渡す。
image : ndarray, optional
    The picture itself, grey or ``(H, W, 3)``, for the groups ``gray``, ``color`` and ``texture``.
features : str or list, optional
    Groups and single items, for example ``"basic gray circularity"``. Groups: ``basic``, ``shape``, ``moments``, ``gray``,
    ``color``, ``texture``, ``pattern``; ``"all"`` takes all that is possible. Default ``basic`` and ``shape``. Only what is asked
    for is computed. :func:`object_items` explains each item.
spacing : float or tuple, optional
    Size of a pixel, or ``(z, y, x)`` of a voxel, e.g. in mm. Lengths, areas and volumes are then in this unit; places stay in
    pixels. Without it everything is in pixels, and ``notes`` says so.
only : int or list, optional
    Measure these numbers only, for example ``chosen`` of :func:`blob_select_at`.
sort : str, optional
    Order of the rows: ``"area"`` rising, ``"-area"`` falling. Default by number.
pattern : ndarray, optional
    A sample region (mask of the same size) for the group ``pattern``: distance, overlap, does it fit in.
full_scale : float, optional
    灰色原画像の上限。上限に達した部品と超過を ``saturation`` に記録する。
    White level in stored grayscale sample units. Defaults to the integer type's ceiling.
    The table reports the labels and pixel shares of clipped parts when measuring grey
    means or sums, and reports samples above a declared full scale. RGB grey items use BT.601.

Returns
-------
dict
    ``label`` and one array per item, all of length ``n``; ``columns`` (their order), ``units``, ``spacing``, ``notes`` and
    ``missing``: for each item with values that a region cannot have (``nan`` in the column) the reason and the numbers.
    Empty input (``regions`` with 0 regions) returns ``n = 0`` and empty columns (reason: there is nothing to measure).

Notes
-----
A million regions of one pixel are measured in about a second (``basic``). Items that go region by region (``inner_width``,
``inner_height``, ``thickness_mean``, ``thickness_max``, ``pattern_fits``, ``pattern_covers``) are only computed when they are named,
and a warning tells the time beforehand when it is more than ten seconds.

``width``, ``height``, ``ratio``, ``extent`` and some others change when a part is turned: see ``turning`` in :func:`object_items`.

The angle of a nearly round or nearly square region comes only from its pixels: a disc between two pixel centres and a block of
16 by 17 pixels still get a number. Do not use an angle when ``ratio`` or ``elongation`` says that both sides are almost equal.
円や正方形に近い領域の角度は画素だけで決まる。縦横がほとんど同じ時は使わない。

``circularity`` is ``4 pi area / perimeter**2`` as in ``blob_features``. HALCON's quantity of that name is ``circularity_farthest``.

Examples
--------
>>> import numpy as np
>>> lab = np.zeros((40, 60), np.int32); lab[5:25, 5:15] = 1; lab[30, 30] = 2
>>> t = object_table(lab, features="area height circularity")
>>> t["area"].tolist(), t["height"].tolist()
([200.0, 1.0], [20.0, 1.0])
>>> t["missing"]["circularity"][0]["labels"].tolist()
[2]

## 詳しい使い方ガイド

- [blob_analysis ファミリ ガイド](../guides/blob_analysis.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [bridges_to_other_tools](../../../../examples/bridges_to_other_tools.py) — `py -3.11 examples/bridges_to_other_tools.py`
- [learn_good_bad](../../../../examples/learn_good_bad.py) — `py -3.11 examples/learn_good_bad.py`
- [mt_good_bad](../../../../examples/mt_good_bad.py) — `py -3.11 examples/mt_good_bad.py`
- [object_table_select](../../../../examples/object_table_select.py) — `py -3.11 examples/object_table_select.py`

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`measure`)

[blob_features](blob_features.md) · [object_items](object_items.md)

---
*Provenance: objtable.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
