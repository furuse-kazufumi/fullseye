---
op: normalized_mutual_information
dim: imgmetrics
category: information
in: image2d × image2d
out: scalar
gpu: なし
examples: [image_quality_metrics]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# normalized_mutual_information — IMGMETRICS `information` op

- **データ種**: `image2d × image2d` → `scalar`
- **呼び出し**: `import fullseye as fs; fs.ledger.normalized_mutual_information(a, b, bins=64, data_range=None)` (実装を直接呼ぶなら `import imgmetrics; imgmetrics.normalized_mutual_information(a, b, bins=64, data_range=None)`、台帳から引くなら `opsimgmetrics.get("normalized_mutual_information")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

正規化相互情報量 2*I(A;B) / (H(A) + H(B))。同じ絵で 1.0。

周辺エントロピーが両方 0(どちらも一様な絵)のときは、**上限が 0 なので
比が定義できない** ―― 0 除算を避けるために 0 や 1 を返さず ``ValueError``。

## 詳しい使い方ガイド

- [image_difference_metrics ファミリ ガイド](../guides/image_difference_metrics.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [image_quality_metrics](../../../../examples/image_quality_metrics.py) — `py -3.11 examples/image_quality_metrics.py`

## 型が繋がる次の op(`scalar` を入力に取れる)

[luma_limited_u8](../iqa/luma_limited_u8.md) · [rank_data](../iqa/rank_data.md) · [tid2013_index](../iqa/tid2013_index.md)

## 同カテゴリ(`information`)

[image_entropy](image_entropy.md) · [joint_entropy](joint_entropy.md) · [mutual_information](mutual_information.md) · [joint_histogram](joint_histogram.md)

---
*Provenance: imgmetrics.py — IMGMETRICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
