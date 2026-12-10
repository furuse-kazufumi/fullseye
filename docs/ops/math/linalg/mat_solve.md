---
op: mat_solve
dim: math
category: linalg
in: matrix × signal
out: signal
gpu: なし
examples: [math_metrology, poc_colocalization_crosstalk]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# mat_solve — MATH `linalg` op

- **データ種**: `matrix × signal` → `signal`
- **呼び出し**: `import fullseye as fs; fs.ledger.mat_solve(a, b)` (実装を直接呼ぶなら `import mathops; mathops.mat_solve(a, b)`、台帳から引くなら `opsmath.get("mat_solve")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Solve the square linear system ``A x = b`` (LAPACK ``gesv``, LU with
partial pivoting).

*a* must be square ``(n, n)``; *b* is ``(n,)`` or ``(n, k)`` (multiple
right-hand sides). An exactly singular *A* raises ``ValueError``.

**Do not trust the answer of an ill-conditioned system**: a solve loses
about ``log10(cond(A))`` significant digits, so at ``cond > 1e12`` maybe 3
of float64's ~16 digits survive — and *this function cannot tell you that*,
because a near-singular system still "solves". Check :func:`mat_cond`
first; for a rank-deficient or noisy system use :func:`mat_lstsq` /
:func:`mat_pinv` with an explicit ``rcond`` instead.

HALCON: ``solve_matrix``. Returns float64, same trailing shape as *b*.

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

- [blas_threads_and_memory](../guides/blas_threads_and_memory.md) — 行列分解が遅い理由の知識 — BLAS スレッド・キャッシュ・メモリ配置

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [math_metrology](../../../../examples/math_metrology.py) — `py -3.11 examples/math_metrology.py`
- [poc_colocalization_crosstalk](../../../../examples/poc_colocalization_crosstalk.py) — `py -3.11 examples/poc_colocalization_crosstalk.py`

## 型が繋がる次の op(`signal` を入力に取れる)

[mat_lstsq](mat_lstsq.md) · [stat_describe](../stats/stat_describe.md) · [stat_histogram](../stats/stat_histogram.md) · [stat_zscore](../stats/stat_zscore.md) · [interp_linear](../interp_poly/interp_linear.md) · [interp_cubic](../interp_poly/interp_cubic.md) · [interp_scattered](../interp_poly/interp_scattered.md) · [poly_fit](../interp_poly/poly_fit.md)

## 同カテゴリ(`linalg`)

[mat_lstsq](mat_lstsq.md) · [mat_svd](mat_svd.md) · [mat_eigh](mat_eigh.md) · [mat_pinv](mat_pinv.md) · [mat_cond](mat_cond.md) · [mat_lu](mat_lu.md) · [mat_qr](mat_qr.md) · [mat_cholesky](mat_cholesky.md)

---
*Provenance: mathops.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
