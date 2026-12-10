---
op: stat_correlation
dim: math
category: stats
in: matrix
out: matrix
gpu: なし
examples: [math_metrology, poc_colocalization_crosstalk, poc_ct_fidelity, poc_machine_condition_fusion, poc_thermal_radiometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# stat_correlation — MATH `stats` op

- **データ種**: `matrix` → `matrix`
- **呼び出し**: `import fullseye as fs; fs.ledger.stat_correlation(x)` (実装を直接呼ぶなら `import mathops; mathops.stat_correlation(x)`、台帳から引くなら `opsmath.get("stat_correlation")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Pearson correlation matrix of ``(N, D)`` observations → ``(D, D)``.

Same orientation as :func:`stat_covariance` (rows = observations).
Entries are clipped to ``[-1, 1]`` (floating-point can overshoot by an
ulp), the diagonal is exactly ``1`` and the matrix exactly symmetric by
construction.

**A constant column raises ``ValueError``** (naming the column) instead of
yielding NaN: correlation with a zero-variance variable is mathematically
undefined (0/0), and a NaN that surfaces three ops downstream is the
classic zero-division bug family this module fails closed against. Drop or
perturb the constant column deliberately if that is what you mean.

HALCON: no public tuple operator (see :func:`stat_covariance`).

## ファミリ共通の入力契約(fail-closed)

mathops の全 op は入力を検証してから計算する(黙って通さない):

- **complex 入力は `ValueError`** — float64 への強制変換は虚部を黙って捨てる(numpy は ComplexWarning だけ出して「もっともらしく間違った」実数を返す)。`.real`/`.imag`/`abs()` を明示するか、複素対応の complexops を使う。
- **masked array(masked 要素あり)は `ValueError`** — マスクを剥がして下の生値を使う暗黙変換を拒否。埋める/落とすを明示する。
- **NaN/Inf は全入力で `ValueError`**(件数を明示して拒否 — 結果全体に伝播するため)。
- **形状は厳格**: 1-D と 2-D を暗黙昇格・ブロードキャストしない(vector 枠に matrix、matrix 枠に vector は `ValueError`。reshape を明示する)。
- **サイズ上限**: 行列を取る op と `stat_histogram` の bins は `mathops.MAX_ELEMENTS`(2^26 ≈ 6700 万要素)超で `ValueError`。

## 詳しい使い方ガイド

- [math_metrology ファミリ ガイド](../guides/math_metrology.md)

## 背景知識ガイド(この op の手前にある物理・規約)

- [measurement_uncertainty](../guides/measurement_uncertainty.md) — 計測の不確かさと校正の知識 — 「測れている」を主張するために

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [math_metrology](../../../../examples/math_metrology.py) — `py -3.11 examples/math_metrology.py`
- [poc_colocalization_crosstalk](../../../../examples/poc_colocalization_crosstalk.py) — `py -3.11 examples/poc_colocalization_crosstalk.py`
- [poc_ct_fidelity](../../../../examples/poc_ct_fidelity.py) — `py -3.11 examples/poc_ct_fidelity.py`
- [poc_machine_condition_fusion](../../../../examples/poc_machine_condition_fusion.py) — `py -3.11 examples/poc_machine_condition_fusion.py`
- [poc_thermal_radiometry](../../../../examples/poc_thermal_radiometry.py) — `py -3.11 examples/poc_thermal_radiometry.py`

## 型が繋がる次の op(`matrix` を入力に取れる)

[mat_solve](../linalg/mat_solve.md) · [mat_lstsq](../linalg/mat_lstsq.md) · [mat_svd](../linalg/mat_svd.md) · [mat_eigh](../linalg/mat_eigh.md) · [mat_pinv](../linalg/mat_pinv.md) · [mat_cond](../linalg/mat_cond.md) · [mat_lu](../linalg/mat_lu.md) · [mat_qr](../linalg/mat_qr.md)

## 同カテゴリ(`stats`)

[stat_describe](stat_describe.md) · [stat_histogram](stat_histogram.md) · [stat_covariance](stat_covariance.md) · [stat_zscore](stat_zscore.md)

---
*Provenance: mathops.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
