---
op: fft_generic
dim: 2d
category: frequency
in: image
out: image
halcon: fft_generic
gpu: あり(許可リスト)
examples: [gallery2d_texture_freq]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# fft_log_magnitude — 2D `frequency` op

- `fft_log_magnitude` の互換別名は `fft_generic`。

[`fft_log_magnitude`](fft_image.md)

## 使い方

画像のフーリエ変換の振幅スペクトルを対数圧縮して返す（``log1p(|F|)`` を最大値で正規化）。中心が低周波、周辺が高周波成分に対応する（``fftshift`` 済み）。a, b は未使用。
