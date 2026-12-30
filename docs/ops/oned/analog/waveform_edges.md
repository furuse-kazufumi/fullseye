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
- **呼び出し**: `import fullseye as fs; fs.ledger.waveform_edges(pairs, *, settling_fraction: 'float' = 0.05)` (実装を直接呼ぶなら `import analog_waveforms; analog_waveforms.waveform_edges(pairs, *, settling_fraction: 'float' = 0.05)`、台帳から引くなら `ops1d.get("waveform_edges")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

Use increasing (seconds, level) pairs and sampled, quiet low/high
plateaus. Level estimates are medians near the outer deciles. Each
plateau must dominate its half of the signal and an edge must connect
runs of at least three plateau samples. Short ringing excursions do
not count as edges. Four near-level samples away from either state
can indicate an ambiguous intermediate plateau. Shorter dwells can
remain unresolved. If a ramp retreats below 10% before reaching 90%,
the transition bounds include the earlier start.
Rise and fall are the 10–90% and 90–10% transition durations. High width is
rising-to-falling 50%, period is rising-to-rising 50%, and duty is width
divided by the enclosing period. Positive overshoot and undershoot are
peak excess fractions of the state swing. Settling is from 50% to final
entry into the destination level ± settling_fraction of the swing.
Peak and settling searches stop halfway to the following 50% edge or
at the record end. Settling requires at least three in-band samples
after entry and a tolerance above the estimated noise.

Returns medians of observed events, with value/lower/upper per quantity.
Null means the record does not support that quantity. Bounds use local
sample brackets, slopes and three robust plateau noise deviations.
For a resolved ADC lattice the level bounds include half a code step
on either side, and crossings allow for level and sample quantization.
A trace with only two observed levels cannot identify a code step.
peak bounds allow a half-sample at the adjacent slope. These are
approximate uncertainty bounds for resolved, locally smooth edges,
not confidence intervals or a standards-conformity measurement.
Ambiguous or absent states raise ValueError. Narrow or clipped peaks,
ringing outside the observation window, and gaps can defeat measurement.
Timestamp rounding larger than one thirty-second of the shortest
sample spacing raises ValueError. Subtract the starting tick from
integer device ticks, then convert elapsed ticks to seconds.
入力は時刻とレベル。立上りと立下りは振幅の10–90%間、幅と周期は50%交点間。
デューティは同一周期の幅の比。行き過ぎは振幅に対する比。整定は50%交点から
許容帯への最終進入までで、次の遷移との中点までを見る。標本間隔と台地の雑音から
近似範囲を求め、測れない量は null、明瞭な二状態がなければ例外とする。
短いリンギングは遷移に数えず、中間の台地や大きい雑音で状態が曖昧なら拒否する。
90% に達する前に 10% を下回るランプでは、以前の開始候補も区間に含める。
複数の ADC コードから刻みを識別できる場合は量子化幅を範囲に加える。
時刻の丸めの刻みが最短標本間隔の32分の1を超えると拒む。整数の機器ティックから開始値を引き、経過秒に換算する。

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
