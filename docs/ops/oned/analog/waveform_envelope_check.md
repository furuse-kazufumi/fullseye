---
op: waveform_envelope_check
dim: oned
category: analog
in: table × pairs
out: table
gpu: なし
examples: [analog_waveform_inspection]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# waveform_envelope_check — ONED `analog` op

- **データ種**: `table × pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.waveform_envelope_check(good, candidate, *, axis_key: 'str' = 'time', max_shift: 'float' = 0.0, false_alarm_target: 'float' = 0.1, fit_count: 'int | None' = None, max_gap: 'float | None' = None, adc_step: 'float' = 0.0)` (実装を直接呼ぶなら `import analog_records; analog_records.waveform_envelope_check(good, candidate, *, axis_key: 'str' = 'time', max_shift: 'float' = 0.0, false_alarm_target: 'float' = 0.1, fit_count: 'int | None' = None, max_gap: 'float | None' = None, adc_step: 'float' = 0.0)`、台帳から引くなら `ops1d.get("waveform_envelope_check")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

最初に false_alarm_bound と summary で到達可能な誤報上限を確認する。この上限は校正セット全体での平均に対する。10%には校正用の良品が9本以上必要（全10本なら fit_count=1）。ADC のカウント単位で判定する場合は取得格子をそろえる。

Compare an industrial trace to a band learned from accepted records. / 良品の波形から許容帯を作る。

Pass a table with an increasing axis column and one numeric column per
good trace, in independent acquisition order. CSV tables with a columns
mapping are accepted. Candidate is (axis, value) pairs; the axis can be
time or stroke. Positive shift means the candidate feature arrives later.
The first fit_count traces (default half) form a pointwise median template.
Align this subset once and recompute the median. On a fixed interior grid,
align each remaining trace by bounded mean absolute error and calibrate
the band half-width using the split-conformal rank ceil((m+1)*(1-alpha))
of their maximum absolute residuals. For every record, score both the
reference grid and the aligned record's interior sample positions against
the interpolated template. Match the acquisition grids for the rank
bound. Between different grids the band includes a local chord-error
allowance estimated from the reference's quadratic curvature.
With separate grids and a zero calibrated half-width, adc_step adds one
caller-supplied ADC step in the input value units (default zero).
The right endpoint closes the last hold
interval. Returns pass, fail, or cannot_tell, with signed sides and positive
peak excess for sampled intervals outside the band.
Candidate and reference coverage must be continuous over the shift search.
Timestamps within one millionth of the median reference tick plus their
rounding are treated as equal. A sample interval exceeding max_gap (default 1.5 times the median
reference spacing, in axis units) is treated as missing support.
If floating-point rounding exceeds one thirty-second of a sample
spacing, the comparison gives cannot_tell. For time, subtract the
starting tick in integer device ticks, then convert elapsed ticks to seconds.
A nonzero max_shift can absorb a timing fault. Keep it at zero for
absolute timing. unaligned_peak_excess compares the raw trace with the
same band for diagnosis, in the input unit. It has no separate calibration.

Read the reachable false_alarm_bound and summary first, then the band
result. The false alarm target applies on average over calibration sets and
exchangeable good candidates. A particular band can have a different
rate, for example 2% to 24% for a 10% target. Check the band on unseen
good parts. A 10% target needs at least nine independent calibration
curves after fitting (use fit_count=1 with ten total). If the target
is out of reach, use the widest finite calibrated band and return its
reachable false_alarm_bound with target_met=False. With no calibration
traces, return the template and observed deviation if possible, with
status=cannot_tell and a null rate. Too little interior support or
insufficient candidate coverage also gives cannot_tell.
同じ軸上の各良品を列で渡し、候補は座標と値の対で渡す。前半の中央値を基準に
一定のずれだけを合わせ、後半の最大残差の順序統計量で帯を決める。交換可能な良品を
仮定した校正セット全体での平均的な誤報上限。先頭の false_alarm_bound と summary を確認する。
目標10%でも個々の帯では例えば2〜24%になりうる。
別の良品で帯ごとの誤報率を検証する。10%には適合用とは別に校正用が9本以上必要（全10本なら fit_count=1）。
本数不足時は有限な最大幅と到達可能な false_alarm_bound、target_met=False を返す。
校正用がなければ可能な範囲で基準波形と観測偏差を返し、判定不能・誤報上限は null とする。
順位の保証には取得格子をそろえる。異なる格子では基準の局所二次曲率から弦誤差を見込む。
格子が異なり校正半幅がゼロの場合、adc_step で指定した1カウント分を入力値の単位で加える。既定値はゼロ。
基準格子に加え、各記録の格子間の標本も検査する。右端は最後の保持区間を閉じる。
時刻は基準の刻みの百万分の一と丸め幅の範囲で一致とみなす。
丸めの刻みが標本間隔の32分の1を超えると判定不能。整数の機器ティックから開始値を引き、経過秒に換算する。
軸の不足では判定不能。欠測の補間や軸の局所的な伸縮は扱わない。
最大間隔を超す欠測を拒否する。絶対時刻を検査する場合は max_shift をゼロにする。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [analog_waveform_inspection](../../../../examples/analog_waveform_inspection.py) — `py -3.11 examples/analog_waveform_inspection.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](../signal/spectrogram_calibrated.md)

## 同カテゴリ(`analog`)

[waveform_edges](waveform_edges.md) · [waveform_harmonics](waveform_harmonics.md) · [scale_sensor_signal](scale_sensor_signal.md) · [align_signals](align_signals.md)

---
*Provenance: analog_records.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
