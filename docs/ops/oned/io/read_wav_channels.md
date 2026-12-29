---
op: read_wav_channels
dim: oned
category: io
in: file
out: table
gpu: なし
examples: [inspect_stereo_wav]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.0  # fullseye lib version this note was generated for
---

# read_wav_channels — ONED `io` op

- **データ種**: `file` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.read_wav_channels(recording)` (実装を直接呼ぶなら `import dsp; dsp.read_wav_channels(recording)`、台帳から引くなら `ops1d.get("read_wav_channels")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Open a stereo or multichannel WAV recording and keep each signed waveform.

WAV を開いて符号つきのチャンネル列を分けて返す。各列は同じ時刻の標本を持つ。

Pass a path or in-memory WAV bytes (also a 1-D uint8 buffer from MCP).
Returns a table with ``channel_1``, ``channel_2``, … float64 columns in
interleave order, ``rate`` [Hz], ``encoding``, ``channel_count``,
``channel_mask`` (0 if unspecified), ``valid_bits`` and ``time_origin``
(0 s at the first sample). PCM is in signed full-scale units (FS).
Float values retain their numerical scale, including values beyond ±1 FS.

Supports little-endian RIFF with PCM 8/16/24/32 and IEEE float32,
including extensible headers. Additional RIFF/WAVE codecs require optional
SoundFile and an independently declared frame count for compressed data.
Raises ValueError for malformed headers, incomplete frames, non-finite
samples, files beyond 16 MiB or more than 4,194,304 decoded samples.
PCM と float32 は追加依存なし。未対応の容器、破損、非有限値、上限超過は拒否する。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [inspect_stereo_wav](../../../../examples/inspect_stereo_wav.py) — `py -3.11 examples/inspect_stereo_wav.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](../signal/spectrogram_calibrated.md)

## 同カテゴリ(`io`)

[read_wav](read_wav.md) · [write_wav](write_wav.md) · [read_audio](read_audio.md)

---
*Provenance: dsp.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
