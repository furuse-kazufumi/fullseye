---
op: guided_filter
dim: 2d
category: smoothing
in: image
out: image
halcon: guided_filter
gpu: なし
examples: [gallery2d_smoothing_rank]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# bilateral_filter — 2D `smoothing` op

- `bilateral_filter` の互換別名は `guided_filter`。

[`bilateral_filter`](bilateral_filter.md)

## 使い方

実装は ``bilateral_filter`` と同一(``kind: "bilateral"``)。本来の ガイド付きフィルタ(guided filter、局所線形モデルに基づくエッジ保存平滑化) とは数学的に別のアルゴリズムだが、この代役ではバイラテラルフィルタで 代用している(似た用途=エッジ保存平滑化を満たすための近似、結果の数値は 一致しない)。HALCON の ``guided_filter``（Guided filtering of an image.） の代役。
