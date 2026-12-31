---
op: power_ln
dim: 2d
category: frequency
in: image
out: image
halcon: power_ln
gpu: あり(許可リスト)
examples: [gallery2d_texture_freq]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# fft_log_magnitude — 2D `frequency` op

- `fft_log_magnitude` の互換別名は `power_ln`。

[`fft_log_magnitude`](fft_image.md)

## 使い方

複素画像のパワースペクトルの代役。実装は fft_generic と同一で、入力画像に自前で FFT をかけてから振幅の対数 ``log1p(|F|)`` を最大値正規化して返す（``_sh_freq`` の ``fft_power`` 分岐を共有）。a, b は未使用。
