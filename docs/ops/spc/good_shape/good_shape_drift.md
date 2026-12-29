---
op: good_shape_drift
dim: spc
category: good_shape
in: table × any
out: table
gpu: なし
examples: [good_shape_drift]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# good_shape_drift — SPC `good_shape` op

- **データ種**: `table × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.good_shape_drift(model, recent_shapes, *, false_alarm=0.01, looks=1)` (実装を直接呼ぶなら `import goodshape; goodshape.good_shape_drift(model, recent_shapes, *, false_alarm=0.01, looks=1)`、台帳から引くなら `opsspc.get("good_shape_drift")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Has the process changed? Whether a batch of recent parts varies more than the good parts did, though each may pass.

Pass a batch of shapes with points in the same correspondence as the model's training shapes.
モデルの学習形状と点の対応が揃った形状をまとめて渡す。

For each component the mean of the squared scores is compared with that of the left-out good parts, and what the
components leave with theirs (by ranks). The chance is counted by dealing the parts of both groups anew (permutation test), so
it holds for any distribution, rare variation included. ``false_alarm`` holds for ``looks`` batches together: with
``looks=1`` every batch looked at has its own chance, and after 100 batches at 1 % a false alarm is likelier than not
(63 %). To watch part after part without end, give the ``score`` of :func:`good_shape_inspect` to ``drift_baseline`` and
``drift_monitor``, which are asked for the number of parts between false alarms.

Returns a table: ``changed``, ``component_ratio`` (variance now over then, about their own means), ``component_shift`` (of the
mean, in standard deviations of the good parts), ``component_moment`` (mean square now over then: shift and spread), ``component_p`` (of that), ``rest_ratio``, ``rest_p``,
``p`` (of the batch, all tests together), ``false_alarm`` (``asked``, ``looks``, ``promised``, ``why`` not), ``defects``, ``n``, ``notes``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [good_shape_drift](../../../../examples/good_shape_drift.py) — `py -3.11 examples/good_shape_drift.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`good_shape`)

[good_shape_outline](good_shape_outline.md) · [good_shape_model](good_shape_model.md) · [good_shape_inspect](good_shape_inspect.md) · [good_shape_calibrate](good_shape_calibrate.md)

---
*Provenance: goodshape.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
