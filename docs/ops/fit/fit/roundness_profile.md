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
version: 1.4.6  # fullseye lib version this note was generated for
---

# roundness_profile — FIT `fit` op

- **データ種**: `keypoints` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.roundness_profile(points, *, form_order=3, max_order=8, max_gap_deg=30.0, source_max_order=None)` (実装を直接呼ぶなら `import measure; measure.roundness_profile(points, *, form_order=3, max_order=8, max_gap_deg=30.0, source_max_order=None)`、台帳から引くなら `opsfit.get("roundness_profile")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

輪郭の真円度を測り、角度別の動径偏差と高調波成分を返す。

入力は画素座標の (N,2) の (行, 列) 点列。マスクされた座標を含む行は除外し、
完全に同じ点は一度だけ使う。有効な異なる点が三つ未満なら拒否する。
``status="ok"`` は点が一周そろい、外れ点が無いという意味だけを持つ。真円度を言い切れるのは
``roundness_confirmed`` が真の時、山の数を言い切れるのは ``lobe_count`` が None でない時。
``peak_to_valley_px`` は全部の点の幅で雑音を含み、``fitted_peak_to_valley_px`` は当てはめた形の幅。
幾何距離の最小二乗円を基準とし、点の密集を補正する角度幅で重み付けする。
偏差は外側が正で、角度は右が 0 度、画像上で時計回り。
``form_order`` 以下をうねりより低い形状成分とし、``max_order`` までの
残りをうねりとする。欠測のある輪郭は ``coverage_status="partial_outline"``、点が半円内に
収まる場合は ``"insufficient_coverage"`` とし、円と真円度は暫定値とする。
欠測角度を補間せず、階数不足や極端な悪条件では高調波の結果を None とする。
方位が十分にある全周輪郭では、当てはめ残差の急な跳びを調べ、除外候補を外して
円と高調波を再推定する。``stray_indices`` は入力行の番号で、重複した除外点も列挙する。
除外時は ``status="stray_points"`` になり、``coverage_status`` は残った方位の被覆を示す。
狭いバリやへこみも除外候補になる。欠陥の評価には全点の ``peak_to_valley_px`` と
該当行を確認する。``inlier_peak_to_valley_px`` は残った点だけの山谷差。
両方とも同じ基準円を使う。
``noise_px`` は残差の MAD による推定。``fitted_peak_to_valley_px`` は観測方位上の
当てはめ曲線の山谷差。``peak_to_valley_uncertainty_px`` はノイズと既知の次数上限を超える
成分の RMS の和を 6 倍し、方位間で極値を外す上限を加えた目安。
被覆と次数を確認でき、除外や未解決の跳びがなく、山谷差がこの不確かさを上回り、
当てはめの MAD 尺度がノイズと帯域外 RMS の和の 2 倍を超える場合に ``roundness_confirmed`` が真になる。
ローブ数には、測定と独立に分かっている次数上限 ``source_max_order`` が必要。
等間隔に近い全周観測で、上限と当てはめ範囲を分解できる場合だけ確定する。
最強の二成分の差がノイズと中心推定の影響の範囲内なら ``lobe_count`` は None、
``lobe_count_candidates`` はその二次数を振幅順に返す。
``lobe_count`` が 0 なのは、次数 2 以上のどの成分も山谷差が 1 px 未満という意味で、山が無いという意味ではない
(山谷差 0.3 px の 3 山も 0 になる。小さな山は ``harmonic_amplitude_px`` で見る)。
ローブ数を確定でき、観測点上のうねりの山谷差が 1 px 以上ならうねりを分解済みとする。

``status="ok"`` means only that the points go all the way round and none is a stray.
The roundness is established when ``roundness_confirmed`` is true, and the number of
lobes when ``lobe_count`` is not None. ``peak_to_valley_px`` is the range of all points
and contains the noise. ``fitted_peak_to_valley_px`` is the range of the fitted shape.

Measure a nearly circular, radially single-valued outline in pixel
``(row, col)`` coordinates. The reference is a geometric least-squares
circle, with fixed angular weights computed about an initial geometric
circle. Each bearing's weight is half the sum of its adjacent gaps, each
capped at ``max_gap_deg`` (finite, in (0, 180]); ties share that weight.
The same rule about the final centre weights the profile RMS and the
regular harmonic fit. After rejection, the joint fit uses equal weights
on retained points and adjusts the centre using the first harmonic.
If that fit cannot establish a reference, it falls back to the angularly
weighted geometric circle on those points.

Returns ``center_rc``, ``radius_px``, ``reference_circle``,
``angle_deg`` (sorted, clockwise from +column), ``deviation_px``
(positive outside), ``deviation_pct`` (of radius), ``rms_px``, and ``missing_arcs_deg``
(open intervals exceeding the gap limit, possibly ending above 360).
``coverage_status`` is ``"ok"`` for full angular coverage at the requested gap
limit, ``"partial_outline"`` when there are missing arcs, and
``"insufficient_coverage"`` when the bearings fit inside a semicircle.
The circle and roundness values are provisional under either coverage flag.

On a full outline with at least three distinct bearings per coefficient,
abrupt adjacent differences in the harmonic residuals seed a robust refit.
It clips departures above 5.5 robust scales, estimated from the data
with a relative roundoff floor. ``stray_indices`` lists the zero-based
original rows, including duplicates of rejected points. ``status`` is
``"stray_points"`` when rows were rejected and otherwise matches
``coverage_status``. A narrow burr or dent can be a real surface defect.
Check those rows and ``peak_to_valley_px``, the observed range of all
usable points. ``inlier_peak_to_valley_px`` gives the observed range of
the retained points about the same reference. The arrays, RMS and gap
fields describe the retained points.

A joint sine/cosine fit on the measured bearings splits into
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
largest bearing gap at most 1.25 times the smallest. Two orders within
twice the larger of the residual scale and the amplitude error allowance,
plus twice the estimated effect of centering, leave the count unset.
``lobe_count_candidates`` gives those two orders in decreasing amplitude
order, the single leading candidate when separated, or an empty tuple.
When the count is None, ``waviness_resolved`` is None. Otherwise it
indicates whether the fitted waviness spans at least 1 px at the measured bearings.
``noise_px`` is the Gaussian-scaled median absolute deviation of the
residuals, adjusted for fitted degrees of freedom. It is None when
residual degrees of freedom are unavailable. ``fitted_peak_to_valley_px``
is the fitted range at retained bearings. ``peak_to_valley_uncertainty_px``
adds six times the noise budget to an upper bound on missed extrema
between bearings from the fitted curvature. The noise budget is the
residual noise scale plus the RMS of fitted orders above a known source
bound, with a roundoff floor.
``roundness_confirmed`` requires full coverage, a known source bound
within the fit and the whole fitted band within the sampling limit.
It also requires at least three distinct bearings per fitted coefficient,
a fitted span above the allowance, and a fitted MAD scale above twice
the noise budget across those bearings. An outline with rejected points
or unresolved abrupt jumps keeps its fitted span provisional.
With insufficient coverage, too few independent samples, or relative
singular values below 0.001, harmonic fields are None. Gaps receive no
interpolated values.

Raises ValueError for malformed points, non-finite usable coordinates,
fewer than three distinct usable points, a degenerate or unconverged
circle, a sample at its centre, results outside float64, or invalid parameters.

``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
``reasons`` lists why an answer is undecided and is empty when nothing is left open.
``fullseye.explain_result(result, lang="en")`` puts it into words.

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
