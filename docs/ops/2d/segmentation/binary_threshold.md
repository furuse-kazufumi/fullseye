---
op: binary_threshold
dim: 2d
category: segmentation
in: image
out: region
halcon: binary_threshold
gpu: あり(許可リスト)
examples: [gallery2d_segmentation, threshold_family_agreement]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# otsu — 2D `segmentation` op

- `otsu` の互換別名は `binary_threshold`。

[`otsu`](otsu.md)

## 使い方

大津の判別分析法(Otsu's method)による自動しきい値二値化 (中核の ``otsu`` と同じ関数: 実データの範囲を 256 ビンに分け、argmax ビンの上端で切る)。クラス間分散 を最大化するしきい値を画像のヒストグラムから自動決定する。HALCON の ``binary_threshold``（Segment an image using binary thresholding.）に 相当(HALCON は Otsu 以外の複数アルゴリズムを選べるが、ここでは Otsu 固定)。
