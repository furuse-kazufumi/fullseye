---
op: dots_image
dim: 2d
category: edges
in: image
out: image
halcon: dots_image
gpu: あり(許可リスト)
examples: [gallery2d_edges]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# laplace_of_gauss — 2D `edges` op

- `laplace_of_gauss` の互換別名は `dots_image`。

[`laplace_of_gauss`](laplace_of_gauss.md)

## 使い方

ガウシアンラプラシアン（Laplacian of Gaussian, LoG）フィルタ。σ = 0.5+2.5a のガウス核でラプラシアンを取り、signed01（符号つき値を [0,1]、0.5=応答ゼロ）で正規化する。b は未使用。円形の点状パターン（ドット）はガウシアンの等方性からくる強い LoG 応答を示すため、円形ドットの強調に使われる。
