---
op: auto_threshold
dim: 2d
category: segmentation
in: image
out: region
halcon: auto_threshold
gpu: 鎖の中だけ(許可リスト)
examples: [gallery2d_segmentation, poc_battery_electrode_breathing, poc_bump_coplanarity, threshold_family_agreement]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# otsu — 2D `segmentation` op

- `otsu` の互換別名は `auto_threshold`。

[`otsu`](otsu.md)

## 使い方

実装は ``binary_threshold`` と同一(Otsu の判別分析法による自動 しきい値化)。HALCON の ``auto_threshold``（Segment an image using thresholds determined from its histogram.）は本来ヒストグラムの複数の谷 から**複数のしきい値**(多クラス分割)を決める演算子だが、この代役では 単一の Otsu しきい値による二値化に単純化している(近似の限界)。
