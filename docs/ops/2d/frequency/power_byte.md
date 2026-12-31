---
op: power_byte
dim: 2d
category: frequency
in: image
out: image
halcon: power_byte
gpu: あり(許可リスト)
examples: [gallery2d_texture_freq]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# fft_log_magnitude — 2D `frequency` op

- `fft_log_magnitude` の互換別名は `power_byte`。

[`fft_log_magnitude`](fft_image.md)

## 使い方

実装は ``fft_image`` と同じ(``kind: "fft_power"``、log1p パワース ペクトル)。HALCON では ``power_byte`` は 8bit 出力用のバイト量子化された パワースペクトルを指すが、この代役では ``power_real``/``fft_image`` と 区別せず同じ処理を返す(近似の限界)。HALCON の ``power_byte``（Return the power spectrum of a complex image.）の代役。
