# アナログ波形の測定 / Analog waveform measurements

電圧・電流・圧力・荷重は符号と単位を保ったまま扱う。全演算は Python の
`fullseye.ledger`、Studio の台帳、MCP のパイプラインで利用できる。

Use the existing signal and table types for voltage, current, pressure, and force.
Keep signed values in engineering units. Operators accept a finite signal with an
explicit sample rate, explicit coordinate/value pairs, or a column table as listed below.

| Operator | Input → output | Interpretation and limits |
|---|---|---|
| `waveform_edges` | Time/level pairs → pulse timing table | Rise and fall span the 10% and 90% crossings. Width and period use 50% crossings. Read `conditions`, `notice`, and the individual events in `repeatability`. |
| `waveform_harmonics` | Uniform signal, rate in Hz → harmonic and distortion table | A Hann-windowed FFT locates the strongest tone, and a continuous-frequency fit uses the original samples. Specify the fundamental when it is weaker or the record spans less than one period. THD uses the resolved harmonic RMS, SNR uses fit residual power and SINAD includes residual and harmonic power. ENOB is sine-referred. Colliding orders and orders at DC or Nyquist have null amplitudes. The approximate joint 95% frequency and fundamental amplitude bounds use the residual degrees of freedom, adjacent correlation and detectable ADC quantization. Verify the sampling clock separately. Remove baseline slope first. Baseline slope, amplitude flutter of 2% or more, and 1/f noise can widen or invalidate the intervals. Comparable bases or a changing tone can make the fit unresolved. |
| `waveform_envelope_check` | Good-part columns, candidate pairs → aligned band and excursion intervals | Separate reference subsets fit the template and calibrate the band. The operator rejects gaps within the inspection support, using `max_gap` in axis units (default 1.5 times the median reference spacing). Match reference and candidate acquisition grids for the rank bound. Off-grid checks include a local chord-error allowance from reference curvature. Reacquire a continuous trace if a gap prevents inspection. Excursions hold up to the following coordinate. Use `max_shift=0` when absolute timing matters. Alignment can absorb timing faults. `unaligned_peak_excess` shows the raw trace's largest excursion against the same band. The 10% target applies on average across calibration sets. An individual band may yield 2% to 24%, for example. Use at least nine calibration curves (`fit_count=1` with ten total). With fewer, read `false_alarm_bound` and `target_met`. Without independent calibration curves, `cannot_tell` can still include the template and observed deviation. |
| `scale_sensor_signal` | Seconds/reading pairs → physical units, bounds and statuses | Presets take numeric mA or V. The current preset signals `broken_wire` below its threshold and returns a null measurement. An open wire floating in range can still read `ok`. Zero in the voltage preset is a valid endpoint. Use stuck detection when a sustained flat reading is abnormal for that process. Use well-conditioned calibration endpoints. The peak-to-peak spread of the supplied readings must fit the ADC tolerance exactly. |
| `align_signals` | Two time/value records with rates → shared seconds, values and validity | Use timestamps already expressed in shared seconds and rates in Hz. The operator does not estimate clock offset or relative rate. The operator checks for adjacent samples before allocating the grid. Set `allow_all_gaps=True` only with independently verified units for entirely sparse records. The regular grid stops at or before the latest timestamp. `a_end_offset_s` and `b_end_offset_s` give the tail beyond it. A source sample at a gap or support edge is kept when its timestamp matches the outgoing tick within clock precision. Other missing values return null with a false validity flag. Downsampling reports alias risk from the declared bandwidth or `unknown`. Linear interpolation provides no anti-alias filtering. |

Segment consecutive samples around peaks in the distribution of three-sample means, scoring each dwell by prominence and flatness with a log(sample count) penalty for a reversal. Apply the same penalty as the inclusion cutoff and return both fits with values and evidence in `candidate_details` if an added dwell clears it but falls below the confidence cutoff.

3標本平均の分布のピーク付近で連続標本を区分し、ピークの突出度と平坦度から得点を求め、折り返しには標本数の対数で増える罰則を課す。同じ罰則を採用のしきい値とし、追加の滞留が採用のしきい値を超え確定のしきい値に届かないときは両候補の値と根拠を `candidate_details` に返す。

Supply `adc_step` in the trace's value units when the resolution is known. Otherwise the operator looks for a spacing shared by the observed ADC codes. Quantised samples can share a level across nearby codes. A separate level requires sustained dwell beyond what the edge can explain. When the sampled crossings cannot resolve a positive rise or fall duration, the interval starts at zero. A complete single low-going pulse has a width from its falling midpoint to its rising midpoint. A triangle or sawtooth without sustained levels is outside the timing contract.

ADC の刻みが既知なら測定値と同じ単位で `adc_step` を指定する。省略時は観測した ADC コードに共通する刻みを探す。近接するコードは同じレベルに属し得る。別のレベルには遷移で説明できない持続的な滞留が必要。正の立上り・立下り時間を識別できない場合、区間の下限はゼロになる。完全な単発負パルスの幅は立下りと立上りの中点間で測る。持続レベルのない三角波や鋸歯状波には適用できない。

Timing is supported for two sustained levels with at least 10 samples in each flat part.
Each edge must be no longer than the shorter of its neighboring flats. Ringing after the edge
must be no larger than the greater of the noise and 5% of the step. Baseline drift must be no
larger than the greater of the noise and 5% of the step. ADC quantization,
noise up to 5% of the step, unequal rise and fall times, unequal flat lengths, and edges
shorter than one sample interval are supported.

An intermediate shelf shorter than 6 samples, or a third level closer than 8% of the step to a neighboring level, may be measured as two levels without a notice. `frequency` is the reciprocal of
`period`; its bounds are the reciprocals of the period bounds.

Read `within_contract` and `notice` first. The notice gives a measured value when available
and one next step. Each entry in `conditions` gives `met`, the sampled
`value`, the `limit` and `unit`. The flat length and edge ratio can have sampling allowances.
A null `met` means the check lacks evidence. A short intermediate shelf can be indistinguishable
from a slow edge. `transition_count` reports the estimated count and its plausible lower and
upper counts. For three or more levels, read the ordered signed measurements in `levels`
and `edges`, including any fits in `candidate_details`. Outside the conditions, use the wider
intervals for the available quantities. A lone pulse has no repeat period in the record.

時間計測は持続する二状態が対象。各平坦部に10標本以上あり、各遷移は前後の短い方の平坦部以下で、
遷移後のリンギングと基線変動は、それぞれ雑音と段差の5%の大きい方以下であること。ADC の量子化、段差の5%までの雑音、
立上りと立下りや平坦部の長さの違い、1標本間隔未満の遷移も対象。
6標本未満の中間の棚と、隣のレベルとの差が段差の8%未満の第三のレベルは、知らせが出ないまま2つのレベルとして測ることがある。
`frequency` は `period` の逆数で、下限と上限は周期の上限と下限の逆数。

まず `within_contract` と `notice` を確認する。`notice` には測定できた値と次の手順を一つ示す。
`conditions` は条件ごとの判定 `met`、測定値、
基準値と単位を返す。平坦部の長さと遷移長の比には標本化の幅を見込む。証拠不足の場合は `met` が null。
短い中間台地は緩やかな遷移と区別できないことがある。`transition_count` は推定数とその範囲を示す。
多段波形は `levels` と `edges` に出現順のレベルと符号付き段差を返し、競合する候補は `candidate_details`
に返す。条件外でも測れる量は広い区間で示す。単発のパルスには周期を示す反復がない。

A wandering baseline can produce the same samples as a pulse. An independent baseline measurement or another cycle can resolve some of these cases. The 1% Gaussian white-noise screen bound applies to its noise model. The harmonics tool also screens circular Gaussian 1/f noise and Gaussian random walks. The `provisional` field marks overshoot, undershoot, and both settling times as provisional. These measurements have wide intervals. Use them for inspection.

基線変動とパルスが同じ標本列を生む場合がある。基線を独立に測るか反復周期を追加すると識別できる場合がある。誤報上限1%は独立なガウス白色雑音の検定に対する値。高調波は円環ガウス 1/f 雑音とガウス・ランダムウォークも検査する。行き過ぎ・行き不足・二つの整定時間は `provisional` に示す区間の広い確認用の暫定値。

In a synthetic sweep of 1,000 Gaussian random walks with independent measurement noise, the operator explicitly reported ambiguity in 292 records (29.2%). It returned pulse timing in 13 records (1.3%). The walks used 96–1,024 samples and the measurement-noise RMS was 1.5 times the walk's increment RMS. The share depends on the acquisition and the background.

独立な測定雑音を加えたガウス・ランダムウォークの合成試験1,000件では、292件（29.2%）を明示的に識別困難と判定し、13件（1.3%）でパルス時間量を返した。記録は96–1,024標本で、測定雑音の RMS は増分の RMS の1.5倍。割合は取得条件と背景によって変わる。

The clock comparison for the envelope, stuck timer and alignment uses one millionth of a sample period plus half an ULP for each timestamp. The envelope and timer use the median reference or input spacing, respectively. Alignment uses the declared source period.

The waveform operators that accept timestamps refuse coarse time coordinates when float spacing exceeds one thirty-second of the sample spacing. This can happen when MHz-rate samples are expressed in epoch seconds. Subtract the start tick from integer device ticks, then convert the elapsed ticks to seconds. Alignment accepts adjacent steps within 1% of the declared period plus rounding. Across an omission it also accepts a unique whole number of ticks within that per-tick tolerance.

Use matching acquisition grids for pass/fail decisions at ADC-count resolution, where separate grids can turn quantization differences into false alarms. On separate grids with a zero calibrated half-width, supply `adc_step` in the trace's value units to allow one count. Sensor scaling refuses endpoint cancellation that makes the calibrated high-input endpoint inaccurate.

時刻の浮動小数点の刻みが標本間隔の32分の1を超えると測定を拒む。整数の機器ティックから開始値を引き、経過秒に換算する。
別々の取得格子で校正半幅がゼロの場合は、`adc_step` に入力値の単位で1カウント分を指定できる。換算の桁落ちで入力上端の精度を失うセンサ校正は拒む。

エッジの区間には台地の雑音と隣接相関、遷移形状、量子化を見込む。一致する遷移の平均と、`repeatability` 内の個別結果・ばらつき・平均の標準誤差を用途に応じて使う。
高調波の周波数と基本波振幅は、定常な白色または近似的な AR(1) 残差の下で同時95%の近似区間を返す。標本化クロックの誤差は別途評価する。

## CSV から回答まで / CSV to an answer

In MCP, open a UTF-8 local CSV from an allowed folder using
`fullseye_load_image` with `kind="text"`. On the returned handle, run a pipeline with
`table_read_csv` (`plain: true` for ordinary header/data files),
`table_field_signal` with the measurement column name,
then `waveform_harmonics` with the verified sample rate. Read the answer
from the final value handle. A time column with gaps needs clock alignment
or selection of a contiguous segment before this harmonic analysis.

For unit-bearing CSV, use `table_write_csv` or write the header
`time,volts`, then `# units:,s,V`. Before the data add one comment line
each for `# source:`, `# generated_at:` (ISO 8601), and
`# coordinate_meaning:`, with values after the colons. Plain CSV
returns empty units and metadata.

単位付き CSV は `table_read_csv` で読み、`table_field_signal` で列を選ぶ。
標本化周波数を確認して `waveform_harmonics` に渡す。欠測のある区間は切り出すか、
共通の時刻格子にそろえて有効区間を確認する。

## 未使用良品の誤報率 / False alarms on unseen good records

`false_alarm_target` selects a rank. Under exchangeability,
`false_alarm_bound` and `summary` lead the result. The bound applies across calibrations
of rejecting a good record. A specific fitted band can reject good records
more often. With Gaussian part offsets, one fitted band targeting 10%
rejected 32 of 200 independently drawn good traces (16%). Its rank
bound was 4/41 and the fitted band's conditional probability under the
known Gaussian model was 17.88%.

The default split with 5 or 10 reference records attains marginal rank
bounds of 25% or 16.67%, respectively. Both return a band result with
`target_met=False` at a 10% target. With 10 reference records and
`fit_count=1`, nine remain for calibration and the bound reaches 10%.

The seeded validation in `tests/test_analog_records.py` draws good parts
with AR(1) noise and independent shifts within ±12 ms. Each refit uses
new references and unseen test parts. The fixed-band column uses a
separate set of references and independent good parts.

| Good references | Unseen parts across refits | Unseen parts for one fixed band |
|---:|---|---|
| 5 | Reachable marginal bound 25% | Conditional rate depends on the band |
| 10 | Reachable marginal bound 16.67% | Conditional rate depends on the band |
| 20 | 24/192 alarms (12.5%) | 4/200 alarms (2%) |
| 50 | 11/192 alarms (5.73%) | 22/200 alarms (11%) |

Among the previously passing records selected for defect injection, the
20-reference band detected a local peak of one half-width in 27/89 and
a full width in 89/89. The 50-reference band detected those peaks in
37/80 and 80/80 respectively. Both bands detected every test peak of two
or three full widths. These rates describe the synthetic study.

## 図の検証表 / Figure gates

| Gate | Evidence produced by `examples/analog_waveform_inspection.py` |
|---|---|
| Subject and input → result → truth | Press-fit cross-section, reference and bad-part force, tolerance band and justified excess. Motor winding, measured current, fitted peaks and injected peaks. |
| Failure and limits | Press-fit highlighted outside interval, and a current trace with harmonic energy against its pure-fundamental trace. |
| Shape and order | Press cross-section from polygon vertices, with clearance before contact. Motor winding circuit from points. Curves maintain increasing sample coordinates. |
| Numbers | Display text is taken from the same run and checked against the synthetic formula. These inspection images have no exhibit ledger entry. |
| Scale, resolution and text | Fixed engineering axes and vector series. The export measures Japanese glyph availability, font size, text extent and zero text overlap with the data area. |
| Rendering and determinism | `Drawing` and the diagram window's `DiagramModel.save` path render the same static frame twice and verify identical PNG bytes. Each PNG is its first, middle and last frame. |
| Samples and runtime | The example reports the displayed time samples, full fit length and elapsed export time. The larger independent coverage runs are in `tests/test_analog_records.py` and `tests/test_analog_waveforms.py`. |
| Regeneration | Use `tools/regen_all.py` and `tools/regen_all.py --check` for the generated operator notes, search and cards. |
