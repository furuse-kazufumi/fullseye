---
op: drift_audit_check
dim: spc
category: drift
in: any
out: table
gpu: なし
examples: [poc_thermal_drift_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# drift_audit_check — SPC `drift` op

- **データ種**: `any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.drift_audit_check(lines, *, last_hash=None)` (実装を直接呼ぶなら `import inspectdrift; inspectdrift.drift_audit_check(lines, *, last_hash=None)`、台帳から引くなら `opsspc.get("drift_audit_check")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Check the log of ``drift_monitor`` for lines that were changed, left out, added or swapped.

``lines``: the ``audit_line`` texts. Returns a dict with ``ok`` (True / False), ``first_bad`` (index or None), ``n``,
``last_hash`` and ``says``.

Finds a line that was changed, left out, added or swapped. A log cut off at its end is still a valid chain: that
is found only with ``last_hash``, the hash of the last record kept somewhere else. The hashes have no key, so
somebody who rewrites every line from one on is found only by ``last_hash`` too.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_thermal_drift_metrology](../../../../examples/poc_thermal_drift_metrology.py) — `py -3.11 examples/poc_thermal_drift_metrology.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`drift`)

[drift_baseline](drift_baseline.md) · [drift_monitor](drift_monitor.md)

---
*Provenance: inspectdrift.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
