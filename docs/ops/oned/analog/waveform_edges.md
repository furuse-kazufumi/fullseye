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
- **呼び出し**: `import fullseye as fs; fs.ledger.waveform_edges(pairs, *, settling_fraction: 'float' = 0.05, clip_limits: 'tuple[float, float] | None' = None, adc_step: 'float | None' = None)` (実装を直接呼ぶなら `import analog_waveforms; analog_waveforms.waveform_edges(pairs, *, settling_fraction: 'float' = 0.05, clip_limits: 'tuple[float, float] | None' = None, adc_step: 'float | None' = None)`、台帳から引くなら `ops1d.get("waveform_edges")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

時間計測の適用条件は持続する二つのレベル、各平坦部に10標本以上、各遷移は前後の短い方の平坦部以下、遷移後のリンギングと基線変動は、それぞれ雑音と段差の5%の大きい方以下。ADC の量子化、段差の5%までの雑音、立上りと立下りや滞留長の違い、1標本間隔未満の遷移も対象。conditions に記録から測った値と条件の判定、notice に短い説明を返す。条件外でも測れる値は広い区間で返す。途中の台地と遅い遷移を区別できない場合にその旨を示し、遷移数が不確かなら transition_count に範囲を返す。

Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

Pass increasing (seconds, level) pairs. The timing conditions require two sustained levels.
Each flat part has at least 10 samples. Each edge is no longer than the shorter neighboring
flat part. Ringing after the edge must be no larger than the greater of the noise and
5% of the step. Baseline drift is allowed up to the greater of the noise and 5% of the step.
ADC quantization and noise up to 5% of the step are supported, as are unequal rise and fall
times, unequal dwell lengths and edges shorter than a sample interval.

Rise and fall are measured at 10–90% and 90–10% of the step. Width and period use the 50%
crossings. Duty divides width by period. An unresolved positive duration has a zero lower
bound. A single complete low-going pulse gives width but cannot give a repeat period.
Supply adc_step and clip_limits in the input's value units when known.

Read within_contract, conditions and notice. Each condition lists met, the measured value,
limit and unit. The notice gives a measured value when available and one next step.
A null met means the check lacks evidence. These are checks on the sampled
trace. Ringing, small shelves and drift can be hidden by noise or sampling. A possible shelf
can be indistinguishable from a slow edge. Read transition_count for the count and range.
Outside the timing conditions, read the wider intervals and any candidate_details. Ordered
levels and signed edges remain available for multilevel records. Read unavailable for missing
quantities. Peak and settling values are provisional, and repeatability retains individual events.
An aliased repeat can give samples_per_period and minimum_sample_rate_hz as acquisition guidance.
The pulse presence test has a 1% false-alarm bound for independent Gaussian white noise.
A record without two supported levels can raise ValueError.

入力は増加する時刻（秒）とレベル。時間計測の対象は持続する二つのレベル。各平坦部に10標本以上あり、
各遷移は前後の短い方の平坦部以下。遷移後のリンギングと基線変動は、それぞれ雑音と段差の5%の大きい方以下。
ADC の量子化、段差の5%までの雑音、立上りと立下りや滞留長の違い、1標本間隔未満の遷移も対象。
立上りと立下りは段差の10–90%と90–10%、幅と周期は50%交点で測り、デューティは幅と周期の比。
正の遷移時間を識別できない場合は区間の下限をゼロとする。完全な単発負パルスでも幅を測れるが周期は未取得。
既知の ADC 刻みと飽和端は入力と同じ単位で adc_step と clip_limits に指定する。
within_contract、conditions、notice を参照する。各条件には判定 met、測定値、基準値、単位を返す。
notice には測定できた値と次の手順を一つ示す。
証拠が不足する条件では met は null。リンギング、途中の台地、基線変動は雑音や標本化で識別できないことがある。
途中の台地と遅い遷移を区別できない場合も示す。transition_count に遷移数と範囲を返す。
条件外では広い区間と候補 candidate_details を参照する。多段波形は出現順のレベルと符号付き段差を返す。
未取得の量は unavailable に示す。行き過ぎ・行き不足と整定は暫定値で、repeatability に各事象を残す。
未解像の反復では samples_per_period と minimum_sample_rate_hz を取得の目安にできる。
独立なガウス白色雑音でパルス検定の誤報上限は1%。二つのレベルを支持する証拠がなければ ValueError を返すことがある。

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
