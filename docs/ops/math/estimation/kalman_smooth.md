---
op: kalman_smooth
dim: math
category: estimation
in: matrix × matrix × matrix × matrix × matrix × signal × matrix
out: table
gpu: なし
examples: [estimation_tour, poc_real_bg_kalman_tracking]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# kalman_smooth — MATH `estimation` op

- **データ種**: `matrix × matrix × matrix × matrix × matrix × signal × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.kalman_smooth(z, F, H, Q, R, x0, P0, *, store_predictions: 'bool' = True, method: 'str' = 'exact') -> 'dict'` (実装を直接呼ぶなら `import mathestimation; mathestimation.kalman_smooth(z, F, H, Q, R, x0, P0, *, store_predictions: 'bool' = True, method: 'str' = 'exact') -> 'dict'`、台帳から引くなら `opsmath.get("kalman_smooth")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

線形ガウス状態空間モデル x_{k+1} = F x_k + w(w ~ N(0,Q))、z_k = H x_k + v(v ~ N(0,R))の
Kalman フィルタ(前向き)と Rauch–Tung–Striebel 平滑化(後ろ向き)。

``z`` は (T, m) の観測(NaN の行は欠測として更新を飛ばす)。返り値 ``{"x_filt", "P_filt", "x_smooth", "P_smooth", "nll"}``。
一部の成分だけ NaN の行も、行ごと飛ばす(残りの成分の観測も使わない)。その時は ``RuntimeWarning`` で行数を知らせる。
2.0.0 では、ある成分だけで更新する。
門: 平滑化の結果は、全観測と事前分布を一度に使う最小二乗(一括の MAP)と厳密に一致する。ただし P0 が R よりずっと
大きいと桁が落ちる: 測った例では P0 = 1e8 R で相対 1e-9、1e12 R で 1e-5 ほどずれ、1e16 R では解けずに断る。
解けない共分散(P0 が大きすぎる、Q と P0 がともに 0 など)は、理由を書いた ``numpy.linalg.LinAlgError``(``ValueError`` の一種)。
``store_predictions=False`` recomputes each one-step prediction during the
backward pass, reducing peak memory while preserving the return contract.
The default retains prediction histories and is unchanged.
``method="cholesky"`` shares one factorization between the gain and
likelihood. On a measured 100,000-step case it preserved states and changed
accumulated NLL by 1.75e-10. ``"exact"`` retains the original arithmetic.

## ファミリ共通の入力契約(fail-closed)

mathops の全 op は入力を検証してから計算する(黙って通さない):

- **complex 入力は `ValueError`** — float64 への強制変換は虚部を黙って捨てる(numpy は ComplexWarning だけ出して「もっともらしく間違った」実数を返す)。`.real`/`.imag`/`abs()` を明示するか、複素対応の complexops を使う。
- **masked array(masked 要素あり)は `ValueError`** — マスクを剥がして下の生値を使う暗黙変換を拒否。埋める/落とすを明示する。
- **NaN/Inf は全入力で `ValueError`**(件数を明示して拒否 — 結果全体に伝播するため)。
- **形状は厳格**: 1-D と 2-D を暗黙昇格・ブロードキャストしない(vector 枠に matrix、matrix 枠に vector は `ValueError`。reshape を明示する)。
- **サイズ上限**: 行列を取る op と `stat_histogram` の bins は `mathops.MAX_ELEMENTS`(2^26 ≈ 6700 万要素)超で `ValueError`。

## 詳しい使い方ガイド

- [math_metrology ファミリ ガイド](../guides/math_metrology.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [estimation_tour](../../../../examples/estimation_tour.py) — `py -3.11 examples/estimation_tour.py`
- [poc_real_bg_kalman_tracking](../../../../examples/poc_real_bg_kalman_tracking.py) — `py -3.11 examples/poc_real_bg_kalman_tracking.py`

## 型が繋がる次の op(`table` を入力に取れる)

[dynsys_poincare_section](../dynsys/dynsys_poincare_section.md) · [dwt_inverse](../transform/dwt_inverse.md) · [chebyshev_eval_nd](../numerics/chebyshev_eval_nd.md)

## 同カテゴリ(`estimation`)

[assign_hungarian](assign_hungarian.md) · [hist_distance](hist_distance.md) · [stat_ttest_paired](stat_ttest_paired.md) · [stat_ttest_welch](stat_ttest_welch.md) · [stat_ks_test](stat_ks_test.md) · [stat_chi2_gof](stat_chi2_gof.md) · [crlb_gaussian](crlb_gaussian.md) · [mat_expm](mat_expm.md)

---
*Provenance: mathestimation.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
