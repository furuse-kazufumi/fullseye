---
op: good_shape_inspect
dim: spc
category: good_shape
in: table × pairs
out: table
gpu: なし
examples: [good_shape_from_pictures]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# good_shape_inspect — SPC `good_shape` op

- **データ種**: `table × pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.good_shape_inspect(model, shape, *, false_alarm=0.01, normals=None, robust=True, max_unmeasured=0.0)` (実装を直接呼ぶなら `import goodshape; goodshape.good_shape_inspect(model, shape, *, false_alarm=0.01, normals=None, robust=True, max_unmeasured=0.0)`、台帳から引くなら `opsspc.get("good_shape_inspect")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Inspect a shape against how good parts vary: ok, unsure or defect, where, by how much, and how sure the rate is.

``shape`` is ``(M, d)``, corresponding to the model's points (:func:`good_shape_outline`); a point that was not measured is
NaN. ``false_alarm``: how many good parts may be called a defect; ``unsure`` is what lies beyond the limit for ten
times as many; that is not a promise (74 % of the good parts were unsure at 5 % asked where they varied evenly, not like a bell). ``normals``:
directions for the sign of the rest of point sets. ``robust``: a defect does not pull the fit to itself.
``max_unmeasured``: the share of points that may be missing in a part called ok.

Returns a table: ``verdict``, ``ok`` (True for the verdict ok only), ``score`` (1 at the limit of a defect), ``kind`` of a defect
(``local``; ``size``, with ``size_ratio``; ``global``, the whole part
evenly stretched or sheared, with the matrix ``affine``; ``variation``, a component beyond the good range; ``mirrored``), ``kinds``
(all of them, when a defect has more than one), ``why``,
``beyond`` (points beyond their limit, and the middles of stretches that are only together), ``rest`` (M, d), ``rest_across`` (signed outwards for an outline, in the unit of the shape), ``q``
(squared rest over spread), ``max_q``, ``thresholds``, ``scores_sd``, ``visible_depth`` (M, how far off
a single point must be, after the fit, to be a defect in this part: more where the good parts vary more), ``false_alarm`` (``asked``, ``promised``, ``counted_on``,
``counted_limit``), ``weights`` and ``notes``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [good_shape_from_pictures](../../../../examples/good_shape_from_pictures.py) — `py -3.11 examples/good_shape_from_pictures.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`good_shape`)

[good_shape_outline](good_shape_outline.md) · [good_shape_model](good_shape_model.md) · [good_shape_calibrate](good_shape_calibrate.md) · [good_shape_drift](good_shape_drift.md)

---
*Provenance: goodshape.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
