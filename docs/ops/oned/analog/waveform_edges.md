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

窓と周波数のパルス検定を先に行う。独立なガウス白色雑音で誤報上限1%。3標本平均の分布のピークと平坦な滞留を評価し、標本数の対数で増える罰則を課す。追加の滞留が採用のしきい値を超え確定のしきい値に届かないときは candidate_details に両候補の値と根拠を返す。時間計測は二状態に限る。三段以上では出現順のレベルと符号付き段差、levels seen を返す。滞留に比べ遷移が遅い場合は測定区間を参照する。遷移の遅い合成パルス列の最大相対誤差は幅で約10%、デューティで約11%、立上り時間で約12%。ADC 飽和端は clip_limits で指定する。周期には8標本以上、各台地に3標本以上が必要。行き過ぎ・行き不足・整定時間は確認用の暫定値。

Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

Pass increasing (seconds, level) pairs. Segment consecutive samples around peaks in the
smoothed distribution of three-sample means, scoring each dwell by peak prominence and
flatness with penalties growing as log(sample count) for changes in direction. Use log(sample count)
as the inclusion cutoff and return both fits when extra dwells clear it but fall below 2.7 times that cutoff.

With two sustained levels, measure single edges, pulses and trains. Rise and fall
span 10–90% and 90–10% of the swing. Width and period use the 50% crossings, and
duty divides width by the enclosing period. Period needs at least eight samples per
repeat and three flat samples at each level. A shorter repeat can provide
samples_per_period and minimum_sample_rate_hz as acquisition guidance.
For one complete low-going pulse, width spans its falling and rising midpoints.
If the samples cannot resolve a positive rise or fall duration, its interval starts at zero.
Triangle and sawtooth waves without sustained levels are outside the timing contract.
Slow edges relative to the dwell bias width and rise time. On synthetic slow-edge trains,
the mean signed error was +6.6% for width and duty and −4.8% for rise time. The largest
absolute relative errors were about 10% for width, 11% for duty and 12% for rise time.
A combined rise and fall span of at least half the width can give width and duty
errors above 5%. Read cautions and use the measurement intervals.

For three or more levels, reason gives "levels seen: N" and levels lists dwell
estimates in acquisition order, including revisits. Edges give signed change and
the observed midpoint time. Pulse timing and the two-level summary are unavailable.
If counts compete, shape and status are "undecided", transitions is None, and
candidate_details carries each count's levels, changes, sample spans and scores.
Short shelves, ringing and overlapping level bands can make counts unresolved.

Two-level intervals retain level noise, adjacent correlation, local slopes and
detectable ADC steps. Crossing uncertainty includes differences between local fits
and can widen for a precursor. Repeatability retains individual events, spread and
standard error. Overshoot, undershoot and settling are provisional observations with
wide intervals. Use them for inspection. Read unavailable for missing observations.
The pulse presence test uses a 1% false-alarm bound for independent Gaussian white
noise. A wandering baseline can resemble a pulse. Supply adc_step in input units if known.
Otherwise estimate the shared code spacing from observed differences. Supply clip_limits=(lower, upper)
in input units to detect clipped plateaus and peaks. If timestamps are coarse,
subtract the start tick in integer device ticks before conversion to seconds.

入力は増加する時刻（秒）とレベル。3標本平均の平滑化分布のピーク付近で連続標本を区分し、
ピークの突出度と平坦度から得点を求め、折り返しには標本数の対数で増える罰則を課す。
同じ罰則を採用のしきい値とし、追加の滞留が採用のしきい値を超えその2.7倍に届かないときは両候補を返す。
二状態の単一遷移、パルス、パルス列が時間計測の対象。立上りと立下りは振幅の10–90%と90–10%、
幅と周期は50%交点で測り、デューティは幅と周期の比。周期には1周期につき8標本以上、両台地に各3標本以上が必要。
完全な単発負パルスの幅は立下りから立上りまで。正の遷移時間を識別できない場合は区間の下限をゼロとする。
持続レベルのない三角波や鋸歯状波には適用できない。既知の ADC 刻みは adc_step に指定し、省略時は観測差から推定する。
滞留に比べ遷移が遅いと幅と立上り時間に偏りが出る。遷移の遅い合成パルス列では符号付き相対誤差の平均が
幅とデューティで +6.6%、立上り時間で −4.8%。最大絶対相対誤差は幅で約10%、デューティで約11%、
立上り時間で約12%。幅の半分以上を遷移が占める場合は cautions と測定区間を参照する。
三段以上では reason に levels seen: N を示し、levels は再訪を含む出現順、edges は符号付き段差と中点時刻を返す。
パルス時間量と二状態の要約は未取得。遷移数が競合するときは shape と status が undecided となり、
candidate_details に候補ごとのレベル、段差、標本区間、得点を返す。
二状態の区間には台地の雑音、隣接相関、局所勾配、ADC 刻み、先行波の影響を見込む。
repeatability に事象ごとの値、ばらつきと平均の標準誤差を返す。行き過ぎ・行き不足と整定は暫定値で確認用。
独立なガウス白色雑音でパルス検定の誤報上限は1%。単一記録では基線変動とパルスが識別できないことがある。
ADC 飽和の検出には入力と同じ単位で clip_limits を指定する。時刻の刻みが粗い場合は端末の整数ティックで経過時間を求める。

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
