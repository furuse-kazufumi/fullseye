---
op: spectrogram_calibrated
dim: oned
category: signal
in: table
out: table
gpu: なし
examples: [inspect_stereo_wav]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# spectrogram_calibrated — ONED `signal` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.spectrogram_calibrated(audio, channel=1, win=256, hop: 'int | None' = None, db_ref=0.0, db_floor=-120.0)` (実装を直接呼ぶなら `import dsp; dsp.spectrogram_calibrated(audio, channel=1, win=256, hop: 'int | None' = None, db_ref=0.0, db_floor=-120.0)`、台帳から引くなら `ops1d.get("spectrogram_calibrated")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Measure how loud each frequency is over time in one WAV channel.

WAV の 1 チャンネルについて、周波数別の振幅が時間とともにどう変わるかを測る。

Takes the table from ``read_wav_channels`` and a one-based ``channel``.
Returns a table with ``magnitude[freq, frame]`` (one-sided peak amplitude
in FS), ``freqs`` [Hz] and ``times`` [s] at the midpoint between the
first and last sample of each frame. The even-length periodic Hann is
corrected by its sum. Interior bins are doubled, DC and Nyquist are
single-sided already. An isolated bin-centred sine reads its peak
amplitude. An isolated off-bin tone away from DC and Nyquist can read
about 1.4 dB low at a half-bin offset.

Positive ``db_ref`` [FS] adds ``db`` = 20 log10(magnitude / db_ref)
floored at ``db_floor`` (negative dB). Zero reference disables dB.
Only complete frames are used. The default hop is half the window.
Raises for missing channels, non-finite values, windows below four or
odd, windows longer than the record, hops above win or outputs over
4,194,304 time-frequency cells. Phase is discarded.
偶数長 Hann 窓の和で補正する。ビンの中間にある孤立トーンは約 1.4 dB 低く出ることがある。
短すぎる記録や無効な窓は拒否し、位相は返さない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [inspect_stereo_wav](../../../../examples/inspect_stereo_wav.py) — `py -3.11 examples/inspect_stereo_wav.py`

## 型が繋がる次の op(`table` を入力に取れる)

[waveform_envelope_check](../analog/waveform_envelope_check.md)

## 同カテゴリ(`signal`)

[lowpass](lowpass.md) · [highpass](highpass.md) · [bandpass](bandpass.md) · [envelope](envelope.md) · [rms](rms.md) · [local_std](local_std.md) · [quantize](quantize.md) · [companding_mu_law](companding_mu_law.md)

---
*Provenance: dsp.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
