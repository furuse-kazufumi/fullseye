---
op: add_noise_distribution
dim: 2d
category: noise
in: image
out: image
halcon: add_noise_distribution
gpu: なし
examples: [gallery2d_smoothing_rank]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# add_gaussian_noise — 2D `noise` op

- `add_gaussian_noise` の互換別名は `add_noise_distribution`。

[`add_gaussian_noise`](add_noise_white.md)

## 使い方

画像に加法性ノイズを加える。実装はガウス（正規分布）ノイズのみで、``add_noise_white`` と同じ ``_sh_noise`` の ``gaussian`` 分岐を共有する。乱数は a から決まる固定シード（``int(a*997)+7``）で発生させるため同じ a なら毎回同じノイズになる（決定的）。b がノイズの標準偏差を 0.02〜0.22 に振る。
