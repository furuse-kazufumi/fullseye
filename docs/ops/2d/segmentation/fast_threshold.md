---
op: fast_threshold
dim: 2d
category: segmentation
in: image
out: region
halcon: fast_threshold
gpu: 鎖の中だけ(許可リスト)
examples: [gallery2d_segmentation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# band_threshold — 2D `segmentation` op

- `band_threshold` の互換別名は `fast_threshold`。

[`band_threshold`](h_threshold.md)

## 使い方

固定しきい値による二値化。``x`` が ``(a, a+0.5+0.5b)`` の帯域に入る画素を前景(1)とする（``threshold`` seed op と同じ ``_sh_threshold`` の ``fixed`` 分岐）。a が下限、b が帯域幅（上限）を振る。
