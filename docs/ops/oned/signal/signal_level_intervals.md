---
op: signal_level_intervals
dim: oned
category: signal
in: pairs
out: table
gpu: なし
examples: [machine_sound_changes]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# signal_level_intervals — ONED `signal` op

- **データ種**: `pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.signal_level_intervals(pairs, *, lower: 'float | None' = None, upper: 'float | None' = None, min_duration: 'float' = 0.0, max_gap: 'float' = 0.0)` (実装を直接呼ぶなら `import dsp; dsp.signal_level_intervals(pairs, *, lower: 'float | None' = None, upper: 'float | None' = None, min_duration: 'float' = 0.0, max_gap: 'float' = 0.0)`、台帳から引くなら `ops1d.get("signal_level_intervals")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Find intervals where a sampled level crosses a lower or upper limit.

時刻とレベルの対から、下限未満・上限超過の区間を測る。

Pass (seconds, level) pairs in strictly increasing time order. The level
at row i holds over [time[i], time[i+1]). The last time closes the record.
Use at least one limit. Comparisons are strict; equality is in range.
Merge same-direction runs across in-range gaps <= max_gap seconds, then
discard runs shorter than min_duration seconds. The inclusive limits allow
rounding of decimal timestamps: the tolerance is float64 epsilon times
the larger absolute endpoint in seconds. A zero gap allows no bridging.
An opposite excursion
always breaks the merge, even if subsequently discarded as too short.

Returns parallel columns start, end, duration (seconds), direction
(+1 above, -1 below), peak (maximum above or minimum below), and mean
(time-weighted arithmetic mean including bridged gaps). Output levels
retain input units; averaging dB here does not compute Leq. No events
gives empty columns. Raises ValueError for invalid pairs, limits or times.
標本値を次の時刻まで保持し、最終時刻を観測終了とする。閾値と同値は範囲内。
同方向の区間だけを結合し、結合後に継続時間を判定する。
時間の境界では両端の絶対値の最大値に float64 の機械イプシロンを掛けた許容差を使う。
平均には結合した隙間も含む。dB 入力の平均はエネルギー平均ではない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [machine_sound_changes](../../../../examples/machine_sound_changes.py) — `py -3.11 examples/machine_sound_changes.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](spectrogram_calibrated.md)

## 同カテゴリ(`signal`)

[lowpass](lowpass.md) · [highpass](highpass.md) · [bandpass](bandpass.md) · [envelope](envelope.md) · [rms](rms.md) · [local_std](local_std.md) · [quantize](quantize.md) · [companding_mu_law](companding_mu_law.md)

---
*Provenance: dsp.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
