---
op: waveform_harmonics
dim: oned
category: analog
in: signal
out: table
gpu: なし
examples: [analog_waveform_inspection]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# waveform_harmonics — ONED `analog` op

- **データ種**: `signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.waveform_harmonics(signal, *, rate: 'float', harmonic_count: 'int' = 5, fundamental_hz: 'float | None' = None)` (実装を直接呼ぶなら `import analog_waveforms; analog_waveforms.waveform_harmonics(signal, *, rate: 'float', harmonic_count: 'int' = 5, fundamental_hz: 'float | None' = None)`、台帳から引くなら `ops1d.get("waveform_harmonics")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Fit sampled harmonics and distortion for fractional periods. / 非整数周期の高調波とひずみを測る。

Pass a finite uniformly sampled signal and its rate in Hz. By default
a Hann-windowed FFT locates the strongest tone, refined by a continuous
frequency fit to DC and sinusoids on the unwindowed samples. Near a band
edge or a fold, check a wider residual search for competing minima.
Comparable fits at distinct bases cause refusal. Supply
fundamental_hz when the strongest tone is not the fundamental or the
record is shorter than one period. A short record still needs a
well-conditioned fit. Returns peak amplitudes and each order's nominal
and folded frequency. Aliased orders above Nyquist are flagged. Only
sampled components are identifiable. Frequencies colliding at a folded
frequency, DC or Nyquist have null amplitudes. Attribution-dependent
metrics are null where the fitted orders cannot be separated.

THD is resolved harmonic RMS over fundamental RMS, including modeled
folded harmonics. SNR uses the residual RMS after removing DC and all
fitted sinusoids. SINAD uses harmonic power plus residual power.
ENOB is sine-referred (SINAD_dB - 1.7609) / 6.0206. DC is excluded.
A fundamental indistinguishable from residual noise or numerical
roundoff raises ValueError. Infinite ratios are returned as null.
Frequency and amplitude intervals
are approximate 95% bounds under independent, constant-variance
Gaussian residual noise. Near Nyquist the intervals also allow for
numerical phase error amplified by conditioning. An estimated interval
reaching Nyquist is refused. A prominent coherent residual unexplained
by higher integer orders raises ValueError. This diagnostic can miss
weak interharmonics, slow chirps, close tones, transients and aliases.
Truncated harmonic fits can leave higher-order power in the residual.
最大の線を窓付き FFT で探索し、未窓掛けの標本への当てはめで周波数と振幅を求める。
最大線が基本波でない場合や短い記録では基本波周波数を指定する。折り返し先、
全高調波ひずみ、残差に対する SNR、ひずみ込みの SINAD と正弦波換算 ENOB を返す。
帯域端や折り返しの近くでは探索域を広げ、同程度に適合する異なる基本波があれば拒否する。
ナイキスト付近では位相計算の丸め誤差も含め、推定範囲がナイキストに達した場合は拒否する。
折り返し先が衝突する成分は識別できない。区間は独立な等分散ガウス雑音での近似。
定常な整数次で説明できない強い残差は拒否するが、弱い妨害でも推定は偏りうる。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [analog_waveform_inspection](../../../../examples/analog_waveform_inspection.py) — `py -3.11 examples/analog_waveform_inspection.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](../signal/spectrogram_calibrated.md) · [waveform_envelope_check](waveform_envelope_check.md)

## 同カテゴリ(`analog`)

[waveform_edges](waveform_edges.md) · [waveform_envelope_check](waveform_envelope_check.md) · [scale_sensor_signal](scale_sensor_signal.md) · [align_signals](align_signals.md)

---
*Provenance: analog_waveforms.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
