---
op: roundness_profile
dim: fit
category: fit
in: keypoints
out: table
gpu: なし
examples: [roundness_profile]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# roundness_profile — FIT `fit` op

- **データ種**: `keypoints` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.roundness_profile(points, *, form_order=3, max_order=8, max_gap_deg=30.0, source_max_order=None)` (実装を直接呼ぶなら `import measure; measure.roundness_profile(points, *, form_order=3, max_order=8, max_gap_deg=30.0, source_max_order=None)`、台帳から引くなら `opsfit.get("roundness_profile")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

輪郭の真円度を測り、角度別の動径偏差と高調波成分を返す。

入力は画素座標の (N,2) の (行, 列) 点列。マスクされた座標を含む行は除外し、
完全に同じ点は一度だけ使う。有効な異なる点が三つ未満なら拒否する。
幾何距離の最小二乗円を基準とし、点の密集を補正する角度幅で重み付けする。
偏差は外側が正で、角度は右が 0 度、画像上で時計回り。
``form_order`` 以下をうねりより低い形状成分とし、``max_order`` までの
残りをうねりとする。欠測のある輪郭は ``status="partial_outline"``、点が半円内に
収まる場合は ``"insufficient_coverage"`` とし、円と真円度は暫定値とする。
欠測角度を補間せず、階数不足や極端な悪条件では高調波の結果を None とする。
ローブ数には、測定と独立に分かっている次数上限 ``source_max_order`` が必要。
等間隔に近い全周観測で、上限と当てはめ範囲を分解できる場合だけ確定する。
ローブ数を確定でき、観測点上のうねりの山谷差が 1 px 以上ならうねりを分解済みとする。

Measure a nearly circular, radially single-valued outline in pixel
``(row, col)`` coordinates. The reference is a geometric least-squares
circle, with fixed angular weights computed about an initial geometric
circle. Each bearing's weight is half the sum of its adjacent gaps, each
capped at ``max_gap_deg`` (finite, in (0, 180]); ties share that weight.
The same rule about the final centre weights the profile RMS and fit.

Returns ``center_rc``, ``radius_px``, ``reference_circle``,
``angle_deg`` (sorted, clockwise from +column), ``deviation_px``
(positive outside), ``deviation_pct`` (of radius), ``peak_to_valley_px``
(observed max minus min), ``rms_px``, and ``missing_arcs_deg``
(open intervals exceeding the gap limit, possibly ending above 360).
``status`` is ``"ok"`` for full angular coverage at the requested gap
limit, ``"partial_outline"`` when there are missing arcs, and
``"insufficient_coverage"`` when the bearings fit inside a semicircle.
The circle and roundness values are provisional under either coverage flag.

A joint weighted sine/cosine fit on the measured bearings splits into
``form_px`` (DC through ``form_order``), ``waviness_px`` (higher orders
through ``max_order``), and ``residual_px`` (unmodelled deviation).
Orders must be integers with ``1 <= form_order < max_order``. The indexed
``harmonic_amplitude_px`` includes the absolute DC term at index zero.
``lobe_count_candidate`` is the strongest fitted order from 2 up whose
individual peak to valley is at least 1 px, or zero if none reaches it.
``highest_resolved_order`` is the sampling limit: the largest integer
order with more than two distinct bearings per cycle across the largest
circular gap, including the seam and gaps below ``max_gap_deg``.
``source_max_order`` is an independently known, nonnegative integer upper
bound on the outline's radial harmonic order about the reference centre.
Finite bearings alone cannot rule out higher-order aliases. ``max_order``
controls the fit. ``lobe_count`` confirms the candidate only with a known
source bound inside the fitted band, a candidate within that bound, an
entire fitted band inside the sampling limit, and full coverage with the
largest bearing gap at most 1.25 times the smallest. When the count is
None, ``waviness_resolved`` is None. Otherwise it indicates whether the
fitted waviness spans at least 1 px at the measured bearings.
With insufficient coverage, too few independent samples, or relative
singular values below 0.001, harmonic fields are None. No values are
imputed inside gaps. Noise and outliers can affect the fit and measurements.

Raises ValueError for malformed points, non-finite usable coordinates,
fewer than three distinct usable points, a degenerate or unconverged
circle, a sample at its centre, results outside float64, or invalid parameters.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [roundness_profile](../../../../examples/roundness_profile.py) — `py -3.11 examples/roundness_profile.py`

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`fit`)

[region_perimeter_estimate](region_perimeter_estimate.md) · [fit_circle_geometric](fit_circle_geometric.md) · [fit_curve_principal_axis](fit_curve_principal_axis.md)

---
*Provenance: measure.py — FIT operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
