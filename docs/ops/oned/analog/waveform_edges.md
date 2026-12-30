---
op: waveform_edges
dim: oned
category: analog
in: pairs
out: table
gpu: なし
examples: [analog_waveform_inspection]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# waveform_edges — ONED `analog` op

- **データ種**: `pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.waveform_edges(pairs, *, settling_fraction: 'float' = 0.05, clip_limits: 'tuple[float, float] | None' = None)` (実装を直接呼ぶなら `import analog_waveforms; analog_waveforms.waveform_edges(pairs, *, settling_fraction: 'float' = 0.05, clip_limits: 'tuple[float, float] | None' = None)`、台帳から引くなら `ops1d.get("waveform_edges")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

雑音は区間を広げる。一致する遷移は平均し、不一致の遷移は repeatability の個別結果を読む。ADC の飽和端が既知なら clip_limits で指定する。

Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

Pass increasing (seconds, level) pairs. An edge connects runs of at
least three samples at each plateau. Pool plateau samples across the
record after identifying ramps and ringing. Adjacent noise correlation
sets the effective sample count in plateau_noise. Fit the nearby ramp
samples where locally linear and retain the crossing brackets when
the shape cannot be fit. An earlier ramp attempt can widen the bounds.

Rise and fall span 10–90% and 90–10% of the swing. Width and period
use the 50% rising-to-falling and rising-to-rising crossings. Duty
is width over the enclosing period. Overshoot and undershoot are
observed peak excess fractions of the swing. Settling spans the
50% crossing to final entry into ± settling_fraction of the swing
about the destination level. Peak and settling searches stop halfway
to the next 50% crossing or at the end of the record. The settling
bounds cover all sampled excursions consistent with the estimated
noise and can span the remaining observed dwell.

Measurements contain value, lower and upper. Agreeing events are
averaged. repeatability carries the individual events with their
50% crossing times, their sample standard deviation (spread), and
the standard error of the mean (standard_error). A disagreeing group
has a null summary with its individual results retained. Noise,
fit shape and quantization can widen the approximate bounds.
ADC quantization enters the bounds when a code step can be resolved.
A flat recorded level with unresolved resolution uses the smallest
observed code gap as an upper bound on a shared ADC step.
Supply clip_limits=(lower, upper) in level units when the ADC rails
are known. Clipped plateaus raise ValueError and clipped peaks are
unavailable. Saturation cannot be inferred from an ordinary
flat plateau without rail information. Absent or ambiguous states
also raise ValueError. The unavailable mapping explains missing
observations. Gaps and unobserved narrow peaks limit the method.
If timestamps are too coarse, subtract the start tick in integer
device ticks and convert elapsed ticks to seconds.

入力は増加する時刻（秒）とレベル。両台地に連続する標本が最低三つずつ必要。
ランプとリンギングを分けて全台地の標本を集め、隣接雑音の相関で実効標本数を求める。
遷移を局所直線で当てはめ、適合しない形状では交点を標本間で囲む。先行波も区間に含める。
立上り・立下りは振幅の10–90%間、幅・周期は50%交点間、デューティは幅と周期の比。
行き過ぎは観測ピークの振幅比。整定は50%交点から最終進入までで、次の遷移との中点までを見る。
整定区間は推定した雑音の範囲で最後になりうる逸脱をすべて含む。
一致する事象は平均し、repeatability に各事象とばらつき、平均の標準誤差を返す。不一致なら各事象を読む。
雑音・形状・量子化は近似区間を広げる。平坦な台地で ADC 刻みが不明なら、観測した最小の値の差を刻みの上限とする。
ADC 飽和端が既知なら clip_limits で指定する。
飽和した台地や識別できない状態は例外、欠けた観測量は unavailable で理由を返す。
時刻の丸めが粗い場合は整数の機器ティックで経過時間を求めて秒に換算する。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [analog_waveform_inspection](../../../../examples/analog_waveform_inspection.py) — `py -3.11 examples/analog_waveform_inspection.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](../signal/spectrogram_calibrated.md) · [waveform_envelope_check](waveform_envelope_check.md)

## 同カテゴリ(`analog`)

[waveform_harmonics](waveform_harmonics.md) · [waveform_envelope_check](waveform_envelope_check.md) · [scale_sensor_signal](scale_sensor_signal.md) · [align_signals](align_signals.md)

---
*Provenance: analog_waveforms.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
