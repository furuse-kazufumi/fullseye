---
op: calibrate_sound_pressure
dim: acoustics
category: level
in: signal × signal
out: table
gpu: なし
examples: [machine_sound_changes]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# calibrate_sound_pressure — ACOUSTICS `level` op

- **データ種**: `signal × signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.calibrate_sound_pressure(x, calibration, rate: 'float', tone_hz: 'float', level_db_spl: 'float', *, clip_level: 'float' = 1.0, calibrator_uncertainty_db: 'float | None' = None, min_tone_snr_db: 'float' = 20.0, max_gain_spread_db: 'float' = 0.5, allow_broadband_noise: 'bool' = False)` (実装を直接呼ぶなら `import acoustics; acoustics.calibrate_sound_pressure(x, calibration, rate: 'float', tone_hz: 'float', level_db_spl: 'float', *, clip_level: 'float' = 1.0, calibrator_uncertainty_db: 'float | None' = None, min_tone_snr_db: 'float' = 20.0, max_gain_spread_db: 'float' = 0.5, allow_broadband_noise: 'bool' = False)`、台帳から引くなら `opsacoustics.get("calibrate_sound_pressure")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Convert recorded samples to pascals using a checked calibrator tone.

校正トーンを検証し、録音の標本を Pa に換算する。

Supply two finite mono signals at the same rate [Hz] and recording gain,
measurement samples first (x), then the calibrator recording (calibration).
Fit sine, cosine and DC at tone_hz in blocks of at least 16 cycles and
0.125 s (at least four blocks). This avoids FFT-bin leakage even when the
tone is between bins. The last block also checks any trailing samples.
Require the fitted tone to exceed the residual RMS by min_tone_snr_db
in every block, with phase drift at most 0.20 rad relative to the first.
The spread of the fitted block levels must be <= max_gain_spread_db.
Supply the smaller absolute clipping rail as clip_level, in sample
units. A sample at or beyond that rail invalidates either recording.

Returns valid, reason, tone_found, clipped, recording_clipped and
steady_gain, plus available fit diagnostics. Only a valid result includes
pressure_pa (signed), pa_per_unit, tone_rms and uncertainty_db. The fit
uncertainty (fit_uncertainty_db) combines the largest departure from
the median tone level and the worst residual-to-tone amplitude ratio
expressed in dB. It is an engineering estimate, not a coverage bound.
uncertainty_db combines the fit estimate and the calibrator's one-standard-
deviation uncertainty by root-sum-square. It is a standard uncertainty
estimate, with no promised coverage. It is None if the certificate
uncertainty is unknown.

With allow_broadband_noise=True, a fit failing only the residual limit can
use a broadband fallback. This requires independent, approximately normal
phasor errors in the disjoint blocks, no concentrated line in the residual,
and a positive lower tone bound. The same phase, gain and clipping checks
apply. The fallback adds tone_rms_interval (sample units), a nominal 95%
fit-only interval under that model before screening. Use it for the
statistical precision of tone RMS. Use fit_uncertainty_db for the typically
much wider engineering fit allowance, which uses the full residual and is
at least the maximum dB departure to either bound. Use uncertainty_db when
the certificate uncertainty should also be included.
Fits already accepted by the ordinary checks return the ordinary result.

Raises ValueError for invalid settings or unrepresentable scales.
The uncertainty does not cover interference at the tone frequency,
clipping below an unknown rail, or a gain difference between recordings.
A warning flags many samples at an extreme below clip_level, which can
indicate clipping or quantization. Supply the true rail to check clipping. Confirm
settings and chain independently. No standards conformity is implied.
周波数を指定して正弦波を当てはめ、位相・残差・振幅の安定性と飽和を検査する。
不合格なら Pa と換算係数を返さない。校正器の不確かさが未知なら合成値も未知。
合成値は標準偏差一つ分の推定で、被覆率は保証しない。同一周波数の干渉や未知の飽和は対象外。
極値の繰り返しは飽和や量子化の可能性を警告する。
allow_broadband_noise では位相・ゲイン・飽和の判定を維持し、広帯域雑音の仮定のもとで
トーン実効値の 95% 区間を追加する。校正器の証明書に由来する不確かさは区間に含めない。
トーン実効値の統計精度には区間を、残差とブロック間変動を含む通常ははるかに広い工学的な
見積もりには fit_uncertainty_db を使う。証明書の不確かさも含める場合は uncertainty_db を使う。
2 録音のゲイン一致は利用者が確認する。規格適合を主張しない。

## 詳しい使い方ガイド

- [acoustic_condition_monitoring ファミリ ガイド](../guides/acoustic_condition_monitoring.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [machine_sound_changes](../../../../examples/machine_sound_changes.py) — `py -3.11 examples/machine_sound_changes.py`

## 型が繋がる次の op(`table` を入力に取れる)

[istft](../transform/istft.md) · [acoustic_interface_coefficients](../ultrasonic/acoustic_interface_coefficients.md) · [pulse_echo_ascan](../ultrasonic/pulse_echo_ascan.md) · [sam_cscan](../ultrasonic/sam_cscan.md) · [echo_phase_polarity](../ultrasonic/echo_phase_polarity.md) · [sam_frequency_tradeoff](../ultrasonic/sam_frequency_tradeoff.md)

## 同カテゴリ(`level`)

[octave_bands](octave_bands.md) · [octave_spectrum](octave_spectrum.md) · [weighting_response](weighting_response.md) · [apply_weighting](apply_weighting.md) · [equivalent_level](equivalent_level.md) · [percentile_level](percentile_level.md)

---
*Provenance: acoustics.py — ACOUSTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
