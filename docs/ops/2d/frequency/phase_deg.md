---
op: phase_deg
dim: 2d
category: frequency
in: image
out: image
halcon: phase_deg
gpu: 鎖の中だけ(許可リスト)
examples: [gallery2d_texture_freq]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# fft_phase_display — 2D `frequency` op

- `fft_phase_display` の互換別名は `phase_deg`。

[`fft_phase_display`](phase_rad.md)

## 使い方

複素画像の位相角マップ。``np.angle(F)``（-π〜π）を ``(angle+π)/(2π)`` で [0,1] に線形写像する。a, b は未使用。
