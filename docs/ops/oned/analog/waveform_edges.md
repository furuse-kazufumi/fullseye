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

窓と周波数のパルス検定を先に行う。独立なガウス白色雑音で誤報上限1%。単一記録で基線変動とパルスが識別できない場合がある。未検出時は背景としきい値を返す。複数の形状が適合する場合は shape、reason、levels、edges を確認する。ADC の範囲外で波形が飽和した場合、高さには記録された平坦部を使います。ADC 飽和端の電圧を clip_limits で指定してください。周期測定には1周期あたり最低8標本、両レベルの平坦部に各3標本以上が必要です。立上り・立下り時間の合計がパルス幅の半分以上の場合、幅・デューティの点推定値の誤差が5%を超えることがあります。結果の cautions に表示します。判定には区間を使ってください。遷移数を決められない場合は shape が undecided となり、candidates に遷移数の候補を返す。行き過ぎ・行き不足・整定時間は区間の広い暫定値で、合否判定には使わない。

Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

Pass increasing (seconds, level) pairs. First test for sustained states
with window and frequency tests at a familywise 1% false-alarm bound
under independent Gaussian noise. Additional screens test circular Gaussian 1/f noise,
Gaussian random-walk increments, continuous drift, hum and isolated
spikes. A failed scan names the background and reports an estimated
threshold in input units for the most sensitive window. That threshold
depends on dwell length and is not a guarantee of detection. Dwell-like
interference or a wandering baseline can be indistinguishable from a
true pulse in one record. Pulse period measurement needs at least eight
samples per repeat and at least three flat samples at each level.
A shorter apparent repeat reports samples_per_period and
minimum_sample_rate_hz as acquisition guidance, with period,
frequency, width and duty unavailable. A sufficiently sampled repeat
can retain its spacing when the state levels or edge shape are unresolved.

A complete edge connects at least three samples at each plateau.
Pool the interior samples of matching dwells and use adjacent noise
correlation to determine effective sample counts in plateau_noise.
Interpolate threshold crossings on a locally averaged waveform and
convert level uncertainty to time using the local slope. Where a
linear fit agrees, include the difference between the two estimates.
Earlier ramp attempts can widen the bounds.

Rise and fall span 10–90% and 90–10% of the swing. Width and period
use the 50% rising-to-falling and rising-to-rising crossings. Duty
is width over the enclosing period. If the combined rise and fall time
takes at least half the width, the width and duty point values can be off
by more than 5%. The cautions mapping flags those pulses. Decide using
the intervals. Stable windows can resolve a middle plateau between
same-direction edges. When competing edge counts fit sampled dwells,
shape and status are "undecided", transitions is None and candidates
gives the competing counts. Short dwells, noise and ringing can leave
the count unresolved.
Overshoot and undershoot are observed peak excess fractions of the
swing. Settling spans the
50% crossing to final entry into ± settling_fraction of the swing
about the destination level. Peak and settling searches stop halfway
to the next 50% crossing or at the end of the record. The settling
bounds fit a damped oscillation where resolved and otherwise cover
plausible sampled excursions over the observed dwell. The provisional
list marks overshoot, undershoot and both settling measurements.
Their intervals can be wide. Use them for inspection and keep them
out of pass/fail decisions.

Measurements contain value, lower and upper. Agreeing events are
averaged. repeatability carries the individual events with their
50% crossing times, their sample standard deviation (spread), and
the standard error of the mean (standard_error). A disagreeing group
has a null summary with its individual results retained. The shape
names truncated pulses, unequal heights and multilevel waveforms.
Read levels and edges for their individual plateau and transition
estimates. For unequal heights, period is the spacing of consecutive
pulses measured at their own midpoints. Multilevel stairs have no
shared pulse width, period or duty. Noise,
fit shape and quantization can widen the approximate bounds.
ADC quantization enters the bounds when a code step can be resolved.
A flat recorded level with unresolved resolution uses the smallest
observed code gap as an upper bound on a shared ADC step.
If the ADC flattens a waveform at a rail, the reported height uses the
recorded plateau. Supply the rail voltages as clip_limits=(lower, upper)
in level units. With rail information, clipped plateaus raise ValueError
and clipped peaks are unavailable. Saturation cannot be inferred from an ordinary
flat plateau without rail information. Absent or ambiguous states
without detection evidence raise ValueError. The unavailable mapping explains missing
observations. Gaps and unobserved narrow peaks limit the method.
If timestamps are too coarse, subtract the start tick in integer
device ticks and convert elapsed ticks to seconds.

入力は増加する時刻（秒）とレベル。窓と周波数の検定を行い、独立なガウス白色雑音で全体の誤報上限は1%。
円環ガウス 1/f 雑音、ガウス増分のランダムウォーク、ドリフト、ハム、単発スパイクも検査する。
不検出時は背景と最も感度の高い窓の入力単位での推定しきい値を返す。
しきい値は滞留長に依存する。単一記録では基線変動とパルスが識別できないことがある。
パルスの周期測定には1周期あたり最低8標本、両レベルの平坦部に各3標本以上が必要。
短い反復では samples_per_period と minimum_sample_rate_hz を取得目安として返し、
周期・周波数・幅・デューティは未取得とする。標本数が足りれば台地や遷移の形が未解像でも反復間隔を返せる。
完全な遷移には両台地に連続する標本が最低三つずつ必要。
共通レベルでは台地の内側の標本を集め、隣接雑音の相関で実効標本数を求める。
局所平均の交点と勾配から時間の区間を求め、局所直線も適合する場合は推定値の差を含める。先行波も区間に含める。
立上り・立下りは振幅の10–90%間、幅・周期は50%交点間、デューティは幅と周期の比。
立上り時間と立下り時間の合計が幅の半分以上を占めると、幅・デューティの点推定値の誤差が5%を超えることがある。
該当する場合は cautions に注意を示す。判定には区間を使う。
同方向の遷移の間に安定窓があれば、中間台地を識別できる。短い台地、雑音、リンギングによって
遷移数を決められない場合は shape と status が undecided、transitions が None となり、
candidates に遷移数の候補を返す。
行き過ぎは観測ピークの振幅比。整定は50%交点から最終進入までで、次の遷移との中点までを見る。
整定区間は減衰振動が識別できるときは当てはめから、他の場合は観測滞留中の逸脱から求める。
provisional は行き過ぎ、行き不足、立上りと立下りの整定時間を暫定値として示す。
これらの区間は広くなることがあるため、確認用とし合否判定には使わない。
一致する事象は平均し、repeatability に各事象とばらつき、平均の標準誤差を返す。不一致なら各事象を読む。
途中で切れたパルス、高さの異なるパルス、多段波形は shape で示し、levels と edges で個別の推定を返す。
高さが異なる場合の周期は各パルスの中点の間隔。多段波形に共通の幅・周期・デューティはない。
雑音・形状・量子化は近似区間を広げる。平坦な台地で ADC 刻みが不明なら、観測した最小の値の差を刻みの上限とする。
ADC の範囲外で波形が飽和した場合、高さには記録された平坦部を使う。ADC 飽和端の電圧を clip_limits で指定する。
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
