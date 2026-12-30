---
op: rft_generic
dim: 2d
category: frequency
in: image
out: image
halcon: rft_generic
gpu: あり(許可リスト)
examples: [gallery2d_texture_freq]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# fft_real_magnitude — 2D `frequency` op

- `fft_real_magnitude` の互換別名は `rft_generic`。

[`fft_real_magnitude`](power_real.md)

## 使い方

実数フーリエ変換（real FFT, RFFT）の代役。実装は通常の複素 FFT を計算してから実部の絶対値 ``|Re F|`` を最大値正規化して返すもので、HALCON の rft_generic が実際に計算する半分サイズの実数専用高速変換（対称性を利用したデータ量削減）ではない。a, b は未使用。
