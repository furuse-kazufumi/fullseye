---
op: bin_threshold
dim: 2d
category: segmentation
in: image
out: region
halcon: bin_threshold
gpu: なし
examples: [gallery2d_segmentation, poc_metal_grain_size]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# otsu — 2D `segmentation` op

- `otsu` の互換別名は `bin_threshold`。

[`otsu`](otsu.md)

## 使い方

大津の判別分析法（Otsu's method）による自動しきい値二値化。``binary_threshold``/``auto_threshold`` と同じ ``_sh_threshold`` の ``otsu`` 分岐を共有し、a, b は未使用。しきい値より明るい画素を前景(1)とする。中核の ``otsu`` op と同じ関数(実データの範囲を 256 ビンに分け、argmax ビンの上端で切る)を通るので、答えは ``otsu`` と一致し、[0,1] の外の値も clip しない(2026-11-09 までは [0,1] へ clip してから skimage の大津をかけ、0..255 の float では前景 0 %、定数の像では ``otsu`` と逆の答えを返した)。
