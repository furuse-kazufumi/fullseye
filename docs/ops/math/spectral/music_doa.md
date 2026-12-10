---
op: music_doa
dim: math
category: spectral
in: matrix
out: table
gpu: なし
examples: [spectral_tour]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# music_doa — MATH `spectral` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.music_doa(X, n_sources: 'int | None' = None, *, spacing: 'float' = 0.5, grid_deg=None) -> 'dict'` (実装を直接呼ぶなら `import mathspectral; mathspectral.music_doa(X, n_sources: 'int | None' = None, *, spacing: 'float' = 0.5, grid_deg=None) -> 'dict'`、台帳から引くなら `opsmath.get("music_doa")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

MUSIC(Schmidt 1986): 共分散の雑音部分空間に直交する向きを探す。

P(θ) = 1 / ‖E_nᴴ a(θ)‖²。真の向きでは分母がほぼ 0 になり鋭い峰が立つ。
**前提**: 波源の数が正しい・波源どうしが無相関(相関した波 = 多重反射では部分空間が潰れて峰が消える)。
``n_sources=None`` なら :func:`n_sources_mdl` で推定し、返り値の ``n_sources_estimated`` を True にする。
返り値 ``{"grid_deg", "pseudo_spectrum_db", "doa_deg", "eigenvalues", "n_sources", "n_sources_estimated"}``
(doa は峰の大きさで n 個を選び、角度の昇順で返す。分解能は格子の刻み)。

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

- [spectral_tour](../../../../examples/spectral_tour.py) — `py -3.11 examples/spectral_tour.py`

## 型が繋がる次の op(`table` を入力に取れる)

[dynsys_poincare_section](../dynsys/dynsys_poincare_section.md) · [dwt_inverse](../transform/dwt_inverse.md) · [chebyshev_eval_nd](../numerics/chebyshev_eval_nd.md)

## 同カテゴリ(`spectral`)

[lomb_scargle](lomb_scargle.md) · [ula_snapshots](ula_snapshots.md) · [esprit_doa](esprit_doa.md) · [n_sources_mdl](n_sources_mdl.md) · [hilbert_analytic](hilbert_analytic.md)

---
*Provenance: mathspectral.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
