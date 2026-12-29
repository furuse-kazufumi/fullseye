---
op: object_judge
dim: spc
category: learn
in: table × table
out: table
gpu: なし
examples: [learn_good_bad]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# object_judge — SPC `learn` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.object_judge(model: 'dict', table: 'dict') -> 'dict'` (実装を直接呼ぶなら `import partlearn; partlearn.object_judge(model: 'dict', table: 'dict') -> 'dict'`、台帳から引くなら `opsspc.get("object_judge")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Judge the parts of a table with what :func:`object_learn` has learned: good, bad, or unknown.

Parameters
----------
model : dict
    The answer of :func:`object_learn`, or its ``model``.
table : dict
    One row per part, with the items the model uses.

Returns
-------
dict
    The table with the columns ``verdict`` (``"good"``, ``"bad"``, ``"unknown"``), ``bad_score`` (below 0 good, from 0 bad, ``nan`` when unknown, so that
    ``select_rows(answer, "bad_score < 0")`` keeps the good ones only) and ``reach`` (distance from the nearer kind as a share of the farthest one seen
    while learning; above 1 the part is unlike all samples and therefore unknown, ``nan``: a value is missing) and ``why`` (the reason for an unknown, else empty). ``notes`` tells when 10 or more parts called good are shifted as a whole
    against the good samples; a shift below half a standard deviation (more with few parts) is not told, and with fewer than 10 nothing is looked at. An empty input raises ``ValueError``.

Examples
--------
>>> import numpy as np
>>> x = np.random.default_rng(1).normal(size=(60, 2)); x[30:] += 3
>>> m = object_learn({"a": x[:, 0], "b": x[:, 1]}, good=range(1, 31), bad=range(31, 61))
>>> object_judge(m, {"a": [0.2, 3.0, float("nan")], "b": [0.1, 3.0, 0.0]})["verdict"].tolist()
['good', 'bad', 'unknown']

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [learn_good_bad](../../../../examples/learn_good_bad.py) — `py -3.11 examples/learn_good_bad.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](object_learn.md) · [drift_baseline](../drift/drift_baseline.md)

## 同カテゴリ(`learn`)

[object_learn](object_learn.md)

---
*Provenance: partlearn.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
