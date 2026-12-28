---
op: drift_baseline
dim: spc
category: drift
in: table × scalar
out: table
gpu: なし
examples: [poc_thermal_drift_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# drift_baseline — SPC `drift` op

- **データ種**: `table × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.drift_baseline(streams, threshold, *, version='', golden=None, defect_scores=None)` (実装を直接呼ぶなら `import inspectdrift; inspectdrift.drift_baseline(streams, threshold, *, version='', golden=None, defect_scores=None)`、台帳から引くなら `opsspc.get("drift_baseline")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Learn a period of an inspection that was accepted as good, as the baseline for ``drift_monitor``.

``streams``: dict of name -> 1-D values of one length (30 or more; 500 or more for the promised false-alarm
interval, and whole days or shifts if the line swings with them), with ``"score"`` (higher = more defective, a
part is rejected at ``score >= threshold``) and any others (``"brightness"``, ``"focus"``...). ``golden``: the
same kind of dict for a reference part shot during the period (5 or more shots, 20 are better; ``"score"`` among
them lets the cause be told), or for several of them: a 2-D array, one row per part, the same order later. Take
one that scores like the usual parts and one that scores near the threshold: with none near the threshold,
``drift_monitor`` never says that the parts changed. ``defect_scores``: scores of parts known to be
defective, from the same time and setup (for the miss rate). ``version``: text to keep in the audit record (the
model or recipe version).

A stream other than the score that does not vary at all has no scale to judge changes by: it is kept, named in
``notes`` and not watched. A score that does not vary is refused. ``notes`` also says where the baseline is weak:
strong autocorrelation, few independent values, slow swings within it.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_thermal_drift_metrology](../../../../examples/poc_thermal_drift_metrology.py) — `py -3.11 examples/poc_thermal_drift_metrology.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`drift`)

[drift_monitor](drift_monitor.md) · [drift_audit_check](drift_audit_check.md)

---
*Provenance: inspectdrift.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
