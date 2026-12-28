---
op: drift_monitor
dim: spc
category: drift
in: table × table
out: table
gpu: なし
examples: [poc_thermal_drift_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# drift_monitor — SPC `drift` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.drift_monitor(baseline, streams, *, golden=None, lam=0.1, false_alarm_every=100000, warn_every=None, window=50, at=None, audit_prev=None, previous=None, allow_missing=False, autocorrelation=True)` (実装を直接呼ぶなら `import inspectdrift; inspectdrift.drift_monitor(baseline, streams, *, golden=None, lam=0.1, false_alarm_every=100000, warn_every=None, window=50, at=None, audit_prev=None, previous=None, allow_missing=False, autocorrelation=True)`、台帳から引くなら `opsspc.get("drift_monitor")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Watch a running inspection with a fixed threshold against its baseline: whether it drifts, since when and in which
quantity.

``streams``: dict of name -> 1-D values in time order (one length), with ``"score"``. A name the baseline does
not know is refused, and so is a missing one unless ``allow_missing`` (it is then listed in ``missing`` and in
``cannot_say``). ``golden``: shots of the reference parts from now, after these values (5 or more of each,
shaped as in the baseline). ``false_alarm_every``: one false ``stop`` in about this many parts on a line that
has not changed; ``warn_every`` the same for ``drifting`` (default a tenth of it). Larger is quieter and slower.
``window``: the recent parts for the reject rate. ``previous``: the result of the call before (or a dict of its
``carry`` and ``audit``), to go on from it; without it every call starts afresh, and a slow drift fed in small
lots is found late or not at all. ``at``: time or batch for the audit record (text, best with the time zone, or
a finite number). ``audit_prev``: the ``hash`` of the previous record (default: that of ``previous``, or "").

Returns ``state`` (after the last part), ``worst`` (the worst in this call), ``states`` (0 / 1 / 2 per part),
``since`` (first part of the change that is told about, negative = before this call; None), ``streams`` (per
name, ``"<name>:spread"`` and ``"reject_rate"``: ``state``, ``first_drifting``, ``first_stop``, ``since``,
``direction``, for level and spread also ``ewma``, ``limit_stop``, ``now_sigmas``; ``state`` None = constant in
the baseline, not watched), ``threshold`` (``reject_rate_recent`` is COUNTED on the last ``n_recent`` parts,
those since the change but at least ``window`` and at most 1000 or 20 windows, over the calls, with
``reject_rate_if_imaging_moved`` and ``miss_rate_if_imaging_moved`` ESTIMATED under ``assumption``, NaN where the
baseline has no ``defect_scores`` or no spread to estimate them from;
``estimate_agrees`` False = the count contradicts the estimate, None = too few parts to say), ``golden`` (per
name ``shift``, ``margin``, ``sigmas``, ``moved``, of several reference parts the one that moved most, with all
in ``parts``; None = no spread to judge by, and of several the others are judged), ``cause`` (``none`` / ``imaging`` / ``parts`` / ``unknown``),
``can_say``, ``cannot_say``, ``notes``, ``missing``, ``audit``, ``audit_line`` and ``carry`` (for ``previous``).

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_thermal_drift_metrology](../../../../examples/poc_thermal_drift_metrology.py) — `py -3.11 examples/poc_thermal_drift_metrology.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`drift`)

[drift_baseline](drift_baseline.md) · [drift_audit_check](drift_audit_check.md)

---
*Provenance: inspectdrift.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
