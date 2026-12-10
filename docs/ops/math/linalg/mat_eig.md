---
op: mat_eig
dim: math
category: linalg
in: matrix
out: table
gpu: なし
examples: [gallery_math_stats_linalg]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# mat_eig — MATH `linalg` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mat_eig(a)` (実装を直接呼ぶなら `import mathops; mathops.mat_eig(a)`、台帳から引くなら `opsmath.get("mat_eig")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Eigen-decomposition of a **general** square matrix ``A V = V diag(w)`` (complex in general).

The non-symmetric companion of :func:`mat_eigh`: a rotation has eigenvalues e^{±iθ}, a Markov
matrix has eigenvalue 1 with the stationary distribution as eigenvector. Also returns the
eigenvector condition number ``cond_V`` = κ(V): near-defective matrices (a Jordan block nudged by
1e-10) have κ(V) ~ 1e5+ and their eigenvalues move by √ of a perturbation — computed, not hidden.

Returns a dict: ``w`` (complex, sorted by descending |w|), ``V`` (columns, unit 2-norm),
``residual`` = max|AV − V diag(w)| / max|A|, ``cond_V``.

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

- [gallery_math_stats_linalg](../../../../examples/gallery_math_stats_linalg.py) — `py -3.11 examples/gallery_math_stats_linalg.py`

## 型が繋がる次の op(`table` を入力に取れる)

[dynsys_poincare_section](../dynsys/dynsys_poincare_section.md) · [dwt_inverse](../transform/dwt_inverse.md) · [chebyshev_eval_nd](../numerics/chebyshev_eval_nd.md)

## 同カテゴリ(`linalg`)

[mat_solve](mat_solve.md) · [mat_lstsq](mat_lstsq.md) · [mat_svd](mat_svd.md) · [mat_eigh](mat_eigh.md) · [mat_pinv](mat_pinv.md) · [mat_cond](mat_cond.md) · [mat_lu](mat_lu.md) · [mat_qr](mat_qr.md)

---
*Provenance: mathops.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
