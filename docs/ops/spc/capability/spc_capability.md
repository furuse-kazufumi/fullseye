---
op: spc_capability
dim: spc
category: capability
in: signal
out: table
gpu: なし
examples: [poc_spc]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# spc_capability — SPC `capability` op

- **データ種**: `signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.spc_capability(signal, lsl, usl, sigma=None, subgroup=None, within='rbar')` (実装を直接呼ぶなら `import spc; spc.spc_capability(signal, lsl, usl, sigma=None, subgroup=None, within='rbar')`、台帳から引くなら `opsspc.get("spc_capability")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Process capability indices Cp and Cpk from measurements and spec limits.

``signal`` is a 1-D series of individual measurements; ``lsl`` / ``usl`` are the
lower / upper specification limits (``lsl < usl``). Pass ``None`` for the one that a
one-sided specification does not have: ``cpk`` and ``ppk`` then use the distance to the
other limit, and ``cp``, ``pp`` and ``midpoint`` are None, because there is no width. With the sample mean ``mu``::

    cp  = (USL - LSL) / (6 std)            cpk = min(USL - mu, mu - LSL) / (3 std)
    pp  = (USL - LSL) / (6 std_overall)    ppk = min(USL - mu, mu - LSL) / (3 std_overall)

``std_overall`` is the sample standard deviation of all measurements
(``ddof=1``). Which ``std`` stands under ``cp`` and ``cpk`` is in ``sigma_kind``:

* ``"overall"`` — neither *sigma* nor *subgroup* was given. ``std`` is
  ``std_overall``, so **the value named ``cpk`` is what AIAG and Minitab call
  Ppk** (and ``cp`` is Pp): one column without subgroups does not say how much
  of the spread is short-term. ``note`` says so. (The NIST handbook calls this
  value Cpk, so say which one a customer asks for.)
* ``"within"`` — *subgroup* was given: ``std`` is the spread inside the
  subgroups, and ``cpk`` is the Cpk of AIAG.
* ``"given"`` — ``std`` is the *sigma* that was passed.

*subgroup* is the number of consecutive measurements in a subgroup, or one label
per measurement. ``within="rbar"`` takes the mean of ``range / d2`` over the
subgroups (sizes 2 to 25; d2 is not rounded to the three digits of the tables); ``within="pooled"`` takes
``sqrt(sum((x - subgroup mean)^2) / (N - subgroups))``, without the factor c4 that
Minitab applies by default. ``subgroup=1`` takes the mean moving range of two
neighbours over ``d2 = 1.128``, so there the order of the measurements matters.
A Cpk well above the Ppk means that the process moves between the subgroups.

Returns a dict with ``mean`` / ``std`` / ``cp`` / ``cpk``, ``pp`` / ``ppk``,
``sigma_kind``, ``sigma_method`` (``"sample_std"``, ``"rbar"``, ``"pooled"``,
``"moving_range"``, ``"given"``), ``std_within`` (None when it cannot be known),
``std_overall``, ``note`` and the echoed spec
limits and midpoint. ``Cpk <= Cp`` always, with equality exactly when the
process is centred (``mu`` at the spec midpoint) — pinned in the tests.
``pp`` and ``ppk`` are None when all measurements are equal and *sigma* is given.
Measurements that differ only by the rounding of the arithmetic (16 steps of a double) count as equal.
Near a specification limit, average the signed distances before rounding the reported mean.
規格限界の近くでは、平均の丸め前に符号付きの距離を平均する。

**Raises** ``ValueError``: a non-1-D / empty *signal*, fewer than two points
(no spread to estimate), ``lsl >= usl``, no limit at all, non-finite limits, a non-positive
standard deviation (a constant series has no capability to report), both *sigma*
and *subgroup*, or subgroups from which no spread follows.

$$C_{p k} = \min \left( \frac{U - \mu}{3 \sigma} , \frac{\mu - L}{3 \sigma} \right)$$

σ: 渡した sigma。subgroup を渡した時は群の中の広がり。どちらも無い時は全部の値の標準偏差(n - 1)

C_pk = `cpk` · U = `usl` · L = `lsl` · μ = `mean(signal)` · σ = `return['std']`


$$C_{p} = \frac{U - L}{6 \sigma}$$

σ: 渡した sigma。subgroup を渡した時は群の中の広がり。どちらも無い時は全部の値の標準偏差(n - 1)

C_p = `cp` · U = `usl` · L = `lsl` · σ = `return['std']`


$$P_{p k} = \min \left( \frac{U - \mu}{3 s} , \frac{\mu - L}{3 s} \right)$$

P_pk = `ppk` · U = `usl` · L = `lsl` · μ = `mean(signal)` · s = `std(signal, ddof=1)`


$$P_{p} = \frac{U - L}{6 s}$$

P_p = `pp` · U = `usl` · L = `lsl` · s = `std(signal, ddof=1)`


## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_spc](../../../../examples/poc_spc.py) — `py -3.11 examples/poc_spc.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`capability`)

—

---
*Provenance: spc.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
