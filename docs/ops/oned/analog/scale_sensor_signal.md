---
op: scale_sensor_signal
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

# scale_sensor_signal — ONED `analog` op

- **データ種**: `pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.scale_sensor_signal(pairs, *, unit: 'str', output_low: 'float', output_high: 'float', mode: "Literal['4-20ma', '0-10v', 'two-point']" = '4-20ma', input_low: 'float | None' = None, input_high: 'float | None' = None, broken_below: 'float | None' = None, stuck_duration: 'float | None' = None, stuck_tolerance: 'float' = 0.0, input_uncertainty: 'float' = 0.0)` (実装を直接呼ぶなら `import analog_records; analog_records.scale_sensor_signal(pairs, *, unit: 'str', output_low: 'float', output_high: 'float', mode: "Literal['4-20ma', '0-10v', 'two-point']" = '4-20ma', input_low: 'float | None' = None, input_high: 'float | None' = None, broken_below: 'float | None' = None, stuck_duration: 'float | None' = None, stuck_tolerance: 'float' = 0.0, input_uncertainty: 'float' = 0.0)`、台帳から引くなら `ops1d.get("scale_sensor_signal")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

時刻の丸め幅が標本周期に近い場合は、整数の機器ティックで経過時間を求め、秒に換算してから浮動小数点にする。

Convert readings to engineering units and label faults. / 入力を工学単位に換算し異常を示す。

Use (seconds, reading) pairs. Presets take numeric mA or V; two-point
mode requires increasing input endpoints. A reversed output span is
allowed. A reading below broken_below is broken_wire (default below
3.6 mA in the current preset). The voltage and custom modes require an
explicit threshold to diagnose a break. Equality is below_range at that
threshold, and in range at calibration endpoints. A stuck window is
in range throughout, spans at least stuck_duration seconds and has
peak-to-peak input <= stuck_tolerance on the supplied readings. The
timer treats timestamps within one millionth of the median sample
period plus their rounding as equal. Use well-conditioned calibration
endpoints. When they cancel in floating point and lose accuracy at
the high input endpoint, the calibration is refused.
A rounding step above one thirty-second of the shortest sample
spacing raises ValueError. Subtract the starting tick in integer
device ticks, then convert elapsed ticks to seconds.
Stuck detection requires an operating condition
in which a flat trace is abnormal. Disable it with duration=None.
Returns values (out-of-range extrapolations, broken wires null), status
per row, and lower/upper limits propagating a symmetric input error
bound with an exact affine calibration. Use a continuous, gap-free trace
when detecting stuck intervals. This is threshold-based fault indication.
An open wire floating above the threshold can appear in range. Use
hardware open-wire diagnostics for that failure mode.
断線しきい値、範囲外、指定時間以上の平坦な区間を区別する。電圧と任意の二点
校正では断線しきい値が必要。断線の換算値は null、範囲外は外挿する。
平坦が異常な工程でのみ固着判定を有効にする。誤差幅は入力の誤差を線形に伝播する。
時刻は標本の中央値の刻みの百万分の一と丸め幅の範囲で一致とみなす。
浮動小数点の桁落ちで入力上端の換算精度を失う校正端点は拒む。
時刻の丸め幅が標本周期に近い場合、整数の機器ティックから開始値を引き、経過秒に換算してから浮動小数点にする。
丸めの刻みが最短標本間隔の32分の1を超えると例外にする。
入力が範囲内に浮いた断線はこの判定では検出できない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [analog_waveform_inspection](../../../../examples/analog_waveform_inspection.py) — `py -3.11 examples/analog_waveform_inspection.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](../signal/spectrogram_calibrated.md) · [waveform_envelope_check](waveform_envelope_check.md)

## 同カテゴリ(`analog`)

[waveform_edges](waveform_edges.md) · [waveform_harmonics](waveform_harmonics.md) · [waveform_envelope_check](waveform_envelope_check.md) · [align_signals](align_signals.md)

---
*Provenance: analog_records.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
