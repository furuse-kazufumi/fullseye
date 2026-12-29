---
op: metrics_table
dim: imgmetrics
category: report
in: metrics
out: table
gpu: なし
examples: [image_quality_metrics]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# metrics_table — IMGMETRICS `report` op

- **データ種**: `metrics` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.metrics_table(report, order: 'list[str] | None' = None)` (実装を直接呼ぶなら `import imgmetrics; imgmetrics.metrics_table(report, order: 'list[str] | None' = None)`、台帳から引くなら `opsimgmetrics.get("metrics_table")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

報告を ``(名前, 値)`` の表にする ―― 条件の行も**必ず一緒に**並べる。

数値だけの表を作れないようにしてあるのがこの op の主旨。``contract`` の
各項目が ``条件: <名前>`` として同じ表に入る。

- ``report``: ``compare_images`` または ``measure_with`` の返り値(``contract``
  キーを持つ dict)。それ以外は ``MetricContractError``。
- ``order``: 表示する指標名の並び。指定時はここに無い指標を落とし、省略時はキーの辞書順。``report`` に無い
  名前は黙って飛ばし、``"contract"`` は指標として並べない。
- 返り値: ``(名前, 値)`` タプルの list。指標行のあと、``contract`` の各項目を
  ``"条件: data_range"`` のようにキーの辞書順で追加する。値は変換しない
  (``None`` や ``inf`` もそのまま)。

図注や Markdown の表に落とす直前に置く。**条件行を削ってから貼らない**こと
―― ``data_range`` が違う 2 つの PSNR を並べると 48 dB の見かけの差が出る。

## 詳しい使い方ガイド

- [image_difference_metrics ファミリ ガイド](../guides/image_difference_metrics.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [image_quality_metrics](../../../../examples/image_quality_metrics.py) — `py -3.11 examples/image_quality_metrics.py`

## 型が繋がる次の op(`table` を入力に取れる)

[luma_limited_u8](../iqa/luma_limited_u8.md) · [rank_data](../iqa/rank_data.md) · [tid2013_index](../iqa/tid2013_index.md) · [tid2013_by_distortion](../iqa/tid2013_by_distortion.md)

## 同カテゴリ(`report`)

[compare_images](compare_images.md) · [measure_with](measure_with.md) · [data_range_of](data_range_of.md)

---
*Provenance: imgmetrics.py — IMGMETRICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
