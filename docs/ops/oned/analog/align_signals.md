---
op: align_signals
dim: oned
category: analog
in: pairs × pairs
out: table
gpu: なし
examples: [analog_waveform_inspection]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# align_signals — ONED `analog` op

- **データ種**: `pairs × pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.align_signals(a, b, *, rate_a: 'float', rate_b: 'float', target_rate_hz: 'float | None' = None, bandwidth_a: 'float | None' = None, bandwidth_b: 'float | None' = None, allow_all_gaps: 'bool' = False)` (実装を直接呼ぶなら `import analog_records; analog_records.align_signals(a, b, *, rate_a: 'float', rate_b: 'float', target_rate_hz: 'float | None' = None, bandwidth_a: 'float | None' = None, bandwidth_b: 'float | None' = None, allow_all_gaps: 'bool' = False)`、台帳から引くなら `ops1d.get("align_signals")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

入力時刻を事前に共通の秒時刻にそろえる。二つの時計間のオフセットと相対速度は推定しない。

Place two sampled records on a shared seconds grid. / 二つの記録を共通の時刻格子に置く。

Each input is (seconds, value) pairs on its declared clock. Omit missing
samples so gaps appear as integer steps on that clock. Rates are in Hz.
Adjacent intervals may differ from the declared period by up to 1%
plus timestamp rounding. Across a gap, accept a span with a unique
whole number of ticks within that per-tick tolerance. Also accept
spans within 1% of one tick of a whole multiple of the declared or
median observed adjacent period, plus timestamp rounding.
Each channel needs an adjacent pair to check the units. Only set
allow_all_gaps when the units and clock are independently verified.
Supply timestamps already expressed in shared seconds. The operator
does not estimate the offset or relative rate between two clocks.
The grid starts at the earlier first sample and uses target_rate_hz
(default the faster input rate). It stops at or before the latest input.
If rounding exceeds one thirty-second of an input or output sample
period, use elapsed seconds from integer device ticks. Subtract the
starting tick before converting to seconds.
a_end_offset_s and b_end_offset_s report source time beyond the grid.
Interpolate linearly only between
adjacent input samples. At a gap or support boundary, a sample within
one millionth of the channel's sample period plus timestamp rounding
supplies the value. Other points outside support and inside gaps
return null plus a false validity flag. This interpolation approximates intersample
values and performs no anti-alias filtering. For each lowered rate,
Nyquist risk is reported as alias_risk, band_within_nyquist or unknown
depending on the caller's declared highest occupied frequency. Apply
anti-alias filtering before relying on a downsampled trace.
欠測の行は省き、隣接した標本間だけ補間する。欠測は null と無効フラグで表す。
低い標本化周波数では入力帯域の申告値から折り返しの危険を返す。
補間はアンチエイリアス処理を行わず、標本間の値は近似である。
共通の秒時刻を使う。二つの時計間のオフセットと相対速度は推定しない。
欠測と軸の端では、刻みの百万分の一と丸め幅の範囲で
時刻を一致とみなす。それ以外の時刻範囲外は無効とし、格子の末尾を越えた時間を返す。
隣接標本は指定周期の1%と丸め幅まで許容する。欠測区間は同じ刻みごとの許容幅で
回数が一意の場合、または指定・観測周期の整数倍から1周期の1%と丸め幅以内なら受け付ける。
入出力で丸めの刻みが標本周期の32分の1を超える場合は拒む。整数の機器ティックから開始値を引き、経過秒に換算する。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [analog_waveform_inspection](../../../../examples/analog_waveform_inspection.py) — `py -3.11 examples/analog_waveform_inspection.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](../signal/spectrogram_calibrated.md) · [waveform_envelope_check](waveform_envelope_check.md)

## 同カテゴリ(`analog`)

[waveform_edges](waveform_edges.md) · [waveform_harmonics](waveform_harmonics.md) · [waveform_envelope_check](waveform_envelope_check.md) · [scale_sensor_signal](scale_sensor_signal.md)

---
*Provenance: analog_records.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
