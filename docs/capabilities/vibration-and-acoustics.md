---
id: vibration-and-acoustics
title: 振動と音から異常を診断する
title_en: Diagnose faults from vibration and sound
category: 波と信号
ops: [signal_features, envelope_spectrum, bearing_defect_frequencies, octave_spectrum, spectrum, read_wav_channels, spectrogram_calibrated, calibrate_sound_pressure, signal_level_intervals]
examples: [poc_bearing_diagnosis, poc_rail_corrugation, machine_sound_changes]
version: 0.1.11
inputs: [signal]
pipeline: [spectral_kurtosis, envelope_spectrum, bearing_defect_frequencies]
alternatives: [signal_features, octave_spectrum, spectrum, cepstrum, order_spectrum, rms]
limits: 弦(versine)で測る波状摩耗のように伝達関数が 0 になる波長は「欠陥なし」と出る(`poc_rail_corrugation`)。束ねても情報が増えない条件がある(`poc_machine_condition_fusion`)。
calibration: サンプル率 `rate` [Hz] を必ず渡す。軸受の特徴周波数は回転数 [rpm] と幾何から `bearing_defect_frequencies` が先に出す。
---

# 振動と音から異常を診断する

## できること

包絡スペクトル・ケプストラム・オクターブ帯域・軸受の特徴周波数など、回転機械の診断に使う量を出します。周波数は幾何から先に計算できるので、**どのピークを見るべきかを測る前に決められます**。

## What it does

Envelope spectra, cepstra, octave bands and the characteristic frequencies of a rolling-element bearing. The frequencies follow from the geometry, so which peak to look at is decided before measuring, not after.

## 録音を開いて波形と周波数を見る / Open a recording and inspect it

`read_wav_channels` は左右を平均せず、符号つきの標本列、標本率、符号化方式、先頭標本の時刻を表で返します。
`spectrogram_calibrated` は選んだチャンネルの振幅 [FS]、フレーム中央時刻 [s]、周波数 [Hz] を返します。
`db_ref=1.0` でフルスケール基準の dB 列を追加します。

`read_wav_channels` keeps each signed waveform in a table with its sample rate, encoding and time origin.
`spectrogram_calibrated` measures the peak amplitude [FS] of each frequency [Hz] over time [s].
Set `db_ref=1.0` to also return dB relative to full scale. Each time marks the midpoint between the first and last samples of a complete Hann window.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

import fullseye as fs
import numpy as np
from scipy.io.wavfile import write

rate = 8192
with TemporaryDirectory() as folder:
    path = Path(folder) / "recording.wav"
    t = np.arange(rate) / rate
    write(path, rate, (16384 * np.sin(2 * np.pi * 256 * t)).astype(np.int16))
    # 自分の録音は path を録音ファイルの Path に置換 / Set path to your own WAV file.
    audio = fs.read_wav_channels(str(path), start=0.0, duration=1.0)
spec = fs.spectrogram_calibrated(audio, channel=1, db_ref=1.0)
peak = int(np.argmax(spec["magnitude"][:, 0]))
print(float(spec["freqs"][peak]), round(float(spec["magnitude"][peak, 0]), 3))  # Output: 256.0 0.5
```

実ファイルなしで確かめるには [inspect_stereo_wav.py](../../examples/inspect_stereo_wav.py) を実行します。
画面で見る場合は `--show` を付けます。RIFF/WAVE、RF64、Wave64 の PCM と IEEE 浮動小数点データは追加依存なしで読めます。
`start` と `duration` は秒で指定し、それぞれ整数フレームに切り下げます。`time_origin` は選択した先頭フレーム番号を標本率で割った値で、`recording_duration` は全録音の長さ [s] です。
RIFF の data サイズが無効なときは、後続チャンクがなく、末尾まで完全なフレームがある場合に限り復旧し、`size_from_file=True` と `notice` を返します。
上限は選択した区間のデータ 16 MiB と全チャンネル合計 4,194,304 標本です。Hann 窓では周波数ビンの中間にある孤立トーンのピークが約 1.4 dB 低く出ることがあります。

Run [inspect_stereo_wav.py](../../examples/inspect_stereo_wav.py) to try a synthetic signal offline. Add `--show` for the graphs.
The built-in reader handles PCM and IEEE float in RIFF/WAVE, RF64 (sizes from `ds64`) and Wave64 (64-bit chunk sizes).
Other supported WAV codecs use SoundFile and require a file within the byte limit.
For PCM and float, the reader seeks to the excerpt and decodes only the selected frames. It rounds `start` and `duration` down to whole frames and stops at the recording end.

An aligned RIFF recording cut short with agreeing original sizes reports “cut short: N of M frames.” Recovery refuses an ambiguous final byte when it cannot tell a sample from RIFF padding.
`time_origin` is the first selected frame divided by the sample rate. `recording_duration` is the duration of the whole recording in seconds.
When a RIFF data size is unusable, the reader checks for following chunks and partial frames before inferring the size from the remaining bytes. A recovered table includes `size_from_file=True` and a `notice`.

The selected payload is limited to 16 MiB and 4,194,304 decoded samples across all channels. The effective maximums below are approximate.

| 形式 / Format | 選択できる最大秒数 / Maximum seconds |
|---|---:|
| 44.1 kHz stereo PCM16 | 47.554 |
| 48 kHz mono PCM16 | 87.381 |
| 48 kHz stereo PCM24 or float32 | 43.691 |
| 96 kHz stereo float64 | 10.923 |

Use an even spectrogram window that fits inside the selected excerpt. With a Hann window, the peak of an isolated half-bin tone away from DC and Nyquist can read about 1.4 dB low.
The linear spectrogram shows a fixed 0–1 FS colour range and marks values above 1 FS in the viewer's out-of-range colour.

MCP では `fullseye_load_image(path="sample:stereo.wav")` のハンドルを下の処理へ渡します。
For a local recording, give the loader a `.wav`, `.rf64` or `.w64` path under an open MCP root. The MCP file handle is limited to 16 MiB including headers.

```json
{
  "handle": "<file handle>",
  "stages": [
    {"op": "read_wav_channels", "params": {"start": 0.0}},
    {"op": "spectrogram_calibrated", "params": {"channel": 1, "db_ref": 1.0}}
  ]
}
```

Pass this to `fullseye_pipeline`, then give the desired stage's `value_handle` to `fullseye_show` as `handle`.

MCP のパイプラインでは、`read_wav_channels` の次に `table_field_signal` を置き、`params.key` に `channel_2` などの列名を指定します。別の呼び出しでは WAV ステージの `value_handle` を入力に指定します。

To use one WAV channel as a signal, follow `read_wav_channels` with `{"op": "table_field_signal", "params": {"key": "channel_2"}}`. Choose the field by name, including channels beyond the preview. In a separate pipeline call, use the WAV stage's `value_handle` as the input. The WAV stage reports `rate` in Hz and `time_origin` and `recording_duration` in seconds.

## 校正して録音を比較する / Calibrate and compare recordings

`calibrate_sound_pressure` に測定波形、校正器の録音、共通の標本率、校正周波数と SPL を渡します。2 本とも同じ信号経路・ゲインで録音します。校正器の既知の標準不確かさも指定できます。指定周波数のトーンを直接当てはめ、飽和・残差・位相ずれ・ゲインの変動を検査します。無効な結果から Pa への換算値は得られません。

Pass measurement samples, calibrator samples, the common sample rate, and the calibrator's frequency and SPL to `calibrate_sound_pressure`. Use the same signal chain and recording gain for both. Give the calibrator's standard uncertainty when known. A sine fit at the supplied frequency checks for the tone, clipping and gain drift. Use `pressure_pa` only when `valid` is true. Field calibration and the reported fit uncertainty do not establish conformity to a standard.

The combined uncertainty estimates one standard deviation from the certificate and tone-fit diagnostics. Coverage is unguaranteed. Its scope excludes same-frequency interference, differences in recording gain, and clipping below an unknown rail. Repeated extreme values can indicate clipping below full scale or quantization. Supply the true rail as `clip_level` to check for clipping.

For signed full-scale PCM from `read_wav_channels`, use `clip_level=1 - 2.0**(1 - audio["valid_bits"])` to catch the positive digital rail as well as the negative rail. For other recording chains, use the smaller absolute clipping rail in the units supplied to the operator.

`allow_broadband_noise=True` は独立なブロックで広帯域雑音が支配的と分かっている録音向けです。飽和、位相、振幅、残差の線成分を検査し、トーン実効値の区間を追加します。

Use `allow_broadband_noise=True` when independent blocks have broadband residuals. The fallback keeps the clipping, phase and gain checks and screens the residual for strong lines.

- トーン実効値の統計精度には `tone_rms_interval` を使います。独立な広帯域雑音モデルに基づく選別前の公称 95% 区間です。
- 校正の工学的な余裕には、残差とブロック間変動を含む通常ははるかに広い `fit_uncertainty_db` を使います。証明書の不確かさも含める場合は `uncertainty_db` を使います。
- Use `tone_rms_interval` for the nominal 95% statistical range of fitted tone RMS in input units under the independent Gaussian phasor model before screening.
- Use `fit_uncertainty_db` for the typically much wider engineering fit allowance that includes residual noise and block variation. Use `uncertainty_db` when including the supplied certificate uncertainty.

`signal_level_intervals` は、始点・終点・継続時間・方向・ピーク・時間加重平均を返します。最後に観測終了の時刻を置きます。閾値に等しい標本は範囲内です。

`signal_level_intervals` turns time and level pairs into start, end, duration, direction, peak and time-weighted mean columns. Supply the terminal time as the final row. The default joins across short gaps before applying the duration limit. Set `drop_short_first=True` to prune short excursions first. On a slow rise, the start is the timestamp of the first retained sample strictly above the threshold.

For dB inputs, pass either `noise_level_db` or `quiet_span_s=(start, end)`. The operator returns the interval's energy-averaged level minus the noise level as `above_noise_db`. It marks levels less than 3 dB above noise as `uncertain`.

The gap and duration limits are inclusive and use seconds. Their timestamp tolerance is float64 epsilon times the larger absolute endpoint in seconds. A zero gap disables bridging.

For MCP, import the two calibration inputs as separate `signal` envelopes and pass their handles in measurement/calibrator order to `fullseye_pipeline`. Import interval inputs as a `pairs` envelope with two columns, time in seconds and level in the supplied units.

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:QT_QPA_PLATFORM = 'offscreen'
py -3.11 examples/machine_sound_changes.py --trials --export output-directory
```

The worked example calls `fullseye.compare_recordings` with matched 10 Hz bands. The function reports each recording's analyzed span and omitted tail in seconds and uses complete frames. Use `fullseye.resample(x, rate, new_rate)` to bring differing rates to a common one before comparing. Pass `after_rate` when you have the second rate separately. When it is omitted, differing sample counts or shifted spectral peaks can warn of a possible mismatch. [Worked example](../../examples/machine_sound_changes.py)

Set `false_alarm_rate` for the chance of any false band decision under the independent-frame model. Relative-band intervals account for all requested bands. The default declares a change when the full interval exceeds 0.75 dB in either direction. Frame medians provide a reference that cancels common scaling. Match speed and load. For correlated band levels, space the frames with `frame_stride`. The function returns `cannot_tell` with a required duration per recording if the number of independent frames is too small. `common_changed` has its own 5% false-alarm allowance at the default, separate from the band family. A common shift can be gain or broadband noise.

変化が見つからない場合も、変化がない証明ではありません。録音の組ごとに、帯域の検出に必要な上昇量と下降量を返します。ゆっくり変動するハム音がある機械は各録音を 6 秒以上とし、4 秒なら約 100 帯域までを目安にします。共通変化の誤警報率 5% は帯域群とは別枠です。合成試験では、帯域雑音より約 10 dB 高い新規トーンから安定して検出しました。

“No change found” in the monitored bands is not proof of no change. The pair-specific `rise_limit_db` and `fall_limit_db` give the signed thresholds that the relative band shift must cross for detection. In the full MCP profile, call `fullseye_compare_recordings` with two calibrated `signal` handles, `rate` and `edges_hz`. Its first lines give the conclusion and the thresholds by band.

Use at least 6 s per recording for machines with a slowly moving hum. The review measured false band changes in 8.4% of pairs at 4 s, 4.8% at 5 s and 2% at 6 s, against a 5% target. In a separate synthetic test with slow amplitude modulation, 37 of 500 pairs still showed a false change at 6 s. Allow longer recordings if levels remain correlated. A notice flags sustained band-level drift when visible. With 4 s and the default false-alarm rate, monitor about 100 bands at most. In synthetic trials, a new tone is reliably detected from about 10 dB above the noise in its band.

合成例では 930 Hz を 0–4 s に検出しました。帯域の雑音を差し引いた結果は 67.017 dB SPL、合成振幅の解析解は 66.308 dB SPL でした。相対変化の同時区間は +5.429～+15.003 dB です。ゲインのみの例では共通変化の区間は +2.475～+2.738 dB でした。帯域内 SNR が −9.726 dB の微弱音は判定できませんでした。

The leak example uses `ae_band_power` for 1600–2800 Hz and feeds the frame levels to the interval operator. It recovered 1.256–1.576 s against the injected 1.2500–1.5625 s. Excess band power gave 82.781 dB SPL against 82.786 dB SPL from the random-phase comb's closed-form RMS. The background-only recording yielded zero intervals.

### 検出限界の実測 / Near-limit benchmark

The seed-fixed run used 200 cases with independent Gaussian noise in the two recordings and gains drawn from 0.75 to 1.6. Half contained a tone at the monitored 930 Hz (peak 0.004–0.009 FS before gain) and a hiss burst (RMS 0.019–0.037 FS). The remaining half were controls. A leak hit required overlap with the injected interval. The timing column also required each endpoint to be within two hops (32 ms) of truth.

| 対象 / Target | 検出 / Detection | 誤警報 / False alarms | 時間精度 / Both endpoints within tolerance |
|---|---:|---:|---:|
| 930 Hz | 46/100 | 0/100 | — |
| Hiss | 62/100 | 0/100 | 18/100 |

The previous rule detected 61 of the 100 tones and produced one positive rise in another band. The simultaneous rule produced zero positive rises in other bands in this run. The leak's windowed power blurs its endpoints.

### 漏れ検出時刻の偏り / Leak timing bias

Weak bursts tend to be shortened, with late starts and early ends. Strong bursts can be extended. The independent review injected 0.375 s bursts in white noise. Positive errors are late. Median errors are for detections that overlapped the injected burst.

| 帯域 SNR / Band SNR | 重なった試行 / Overlaps | 開始・終了の誤差中央値 / Median start and end error | 両端が ±32 ms / Both endpoints within ±32 ms |
|---:|---:|---:|---:|
| −3 dB | 63/120 | +134 ms, −156 ms | 0/120 |
| 0 dB | 120/120 | +14 ms, −14 ms | 43/120 |
| +18 dB | 120/120 | −9 ms, +9 ms | 120/120 |

At −3 dB the original rule found 60/120 with median errors of +136 ms and −155 ms. The inclusive duration now retains three more overlapping detections. At each tested stronger level (+3, +6, +12 and +18 dB), the intervals centered on each estimated endpoint with a 32 ms radius contained both true endpoints in 120/120 trials. These are empirical results for the injected bursts. At 0 dB the same intervals covered only 43/120 trials. In the worked example the start interval is [1.224, 1.288] s and the end interval is [1.544, 1.608] s. The true start and end fall within these intervals.

## 向くところ / 向かないところ

**向く**: 予知保全、設備診断、周期のある欠陥。

**向かない**: ★弦(versine)で測る波状摩耗のように、**伝達関数が 0 になる波長**があると、そこは「欠陥なし」と出ます(`poc_rail_corrugation`)。★束ねても情報が増えない条件があります(`poc_machine_condition_fusion`)。

## 最初の 1 本

```python
import fullseye as fs
import numpy as np

t = np.arange(4096) / 4096.0
x = np.sin(2 * np.pi * 120 * t) + 0.05 * np.random.default_rng(0).normal(size=t.size)
f, p = fs.spectrum(x, 4096.0)
print('主ピーク =', float(f[int(np.argmax(p))]), 'Hz')  # Output: 主ピーク = 120.0 Hz
```

## 推奨パイプライン

`spectral_kurtosis` → `envelope_spectrum` → `bearing_defect_frequencies`

`spectral_kurtosis` で共振の帯域(`band_lo`・`band_hi`)を決め → 元の信号とその帯域を `envelope_spectrum(x, rate, low, high)` に渡して包絡の峰を出し → `bearing_defect_frequencies` の予測値と突き合わせる。

`envelope_spectrum` は帯域通過と包絡を中で行う。先に `bandpass` や `envelope` を通した信号を渡さない(包絡を 2 回とると、欠陥の周波数でない所に峰が出る)。

`envelope_spectrum` does the band-pass and the envelope itself: give it the raw signal and the band. An envelope taken twice puts the peak in the wrong place.

## 代替

要約統計は `signal_features`、帯域別は `octave_spectrum`、生スペクトルは `spectrum`、周期の族は `cepstrum`、回転次数は `order_spectrum`。

## 限界

弦(versine)で測る波状摩耗のように伝達関数が 0 になる波長は「欠陥なし」と出る(`poc_rail_corrugation`)。束ねても情報が増えない条件がある(`poc_machine_condition_fusion`)。

## 実寸校正

サンプル率 `rate` [Hz] を必ず渡す。軸受の特徴周波数は回転数 [rpm] と幾何から `bearing_defect_frequencies` が先に出す。

## 裏づけ

- op: `signal_features` / `envelope_spectrum` / `bearing_defect_frequencies` / `octave_spectrum` / `spectrum`
- 例: [`poc_bearing_diagnosis`](../../examples/poc_bearing_diagnosis.py)、[`poc_rail_corrugation`](../../examples/poc_rail_corrugation.py)、[`machine_sound_changes`](../../examples/machine_sound_changes.py)
