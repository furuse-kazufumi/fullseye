---
op: good_shape_calibrate
dim: spc
category: good_shape
in: table × any
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# good_shape_calibrate — SPC `good_shape` op

- **データ種**: `table × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.good_shape_calibrate(model, good_shapes, *, false_alarm=0.01)` (実装を直接呼ぶなら `import goodshape; goodshape.good_shape_calibrate(model, good_shapes, *, false_alarm=0.01)`、台帳から引くなら `opsspc.get("good_shape_calibrate")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure the false-alarm rate on good parts the model was not made from, and let them count for the limits.

Returns the model with these parts added to what the limits are counted on, and ``calibration``: ``n``, ``false_alarms``
(parts called a defect by the model as it was), ``unsure``, ``over_limit`` (score over 1, a defect or not), ``rate``, ``rate_95`` (Wilson interval), ``agrees`` (False when there were more than the asked
rate explains; the limits are then raised to the level these parts support). The new model's rate is not
measured by the same parts: use others for that.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`good_shape`)

[good_shape_outline](good_shape_outline.md) · [good_shape_model](good_shape_model.md) · [good_shape_inspect](good_shape_inspect.md) · [good_shape_drift](good_shape_drift.md)

---
*Provenance: goodshape.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
