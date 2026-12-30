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

独立なガウス白色雑音で誤報上限1%の基本波検定を行う。1/f 雑音とランダムウォークを背景とする検定も行う。周波数の揺らぎが見えるときはその旨を示す。基線の傾きは先に除き、標本化クロックの誤差は別途評価する。

Fit sampled harmonics and distortion for fractional periods. / 非整数周期の高調波とひずみを測る。

Pass a finite uniformly sampled signal and its rate in Hz. First
screen for tone presence with a familywise 1% false-alarm bound
under independent Gaussian noise. Check for the same line against
circular Gaussian 1/f and Gaussian random-walk backgrounds. By default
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
The frequency and fundamental amplitude have approximate joint 95%
bounds for a stationary harmonic with white or approximately AR(1)
Gaussian residuals. Other amplitude bounds are pointwise. The
intervals use the residual degrees of freedom and measured lag-one
correlation. Resolved ADC quantization can add uncertainty for
undithered data. Near Nyquist the bounds include numerical phase
error and can reach the sampling boundary. They are conditional on
the supplied sample rate, which does not measure clock error.
Remove baseline slope before fitting. Baseline slope, amplitude
flutter of 2% or more, and 1/f noise can widen or invalidate the
intervals. Strong structure beyond ADC quantization, residual colour
and higher integer orders can make the stationary fit unresolved.
Resolved phase flutter is reported as changing frequency.
The check can miss weak interference, slow chirps, close tones,
transients and aliases.
独立なガウス白色雑音で全体の誤報上限1%の基本波検定を行う。
円環ガウス 1/f 雑音とガウス・ランダムウォークに対しても線成分を検査する。
最大の線を窓付き FFT で探索し、未窓掛けの標本への当てはめで周波数と振幅を求める。
最大線が基本波でない場合や短い記録では基本波周波数を指定する。折り返し先、
全高調波ひずみ、残差に対する SNR、ひずみ込みの SINAD と正弦波換算 ENOB を返す。
帯域端や折り返しの近くでは探索域を広げ、同程度に適合する異なる基本波があれば拒否する。
周波数と基本波振幅は、定常な白色または近似的な AR(1) 残差の下で同時95%の近似区間。
残差の自由度、隣接相関、残る量子化誤差を区間に含める。時刻基準の誤差は別途評価する。
ナイキスト付近の区間には位相の丸め誤差も含める。折り返し先が衝突する成分は識別できない。
基線の傾きは先に除く。傾き、2%以上の振幅変動、1/f 雑音で区間が広がったり妥当性を失ったりする。
量子化・整数次・残差相関で説明できない強い成分は定常モデルの範囲外。弱い妨害でも推定は偏りうる。
位相の揺らぎを識別できた場合は周波数変動として返す。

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
