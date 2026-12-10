---
op: pairs_to_table
dim: reprconv
category: pairs
in: pairs
out: table
gpu: なし
examples: [representation_conversion]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# pairs_to_table — REPRCONV `pairs` op

- **データ種**: `pairs` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.pairs_to_table(pairs)` (実装を直接呼ぶなら `import reprconv; reprconv.pairs_to_table(pairs)`、台帳から引くなら `opsreprconv.get("pairs_to_table")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

対 ``(N,2)`` → 要約 ``table``。**一方向**。

``x_uniform`` は「列 0 が等間隔か」の判定で、これが False の対を
:func:`pairs_to_signal` に通すと x が黙って落ちる(上の docstring 参照)。
判定は差分の最大値と最小値の開きで行い、閾値は全幅に対して 1e-9(相対)。

Args:
    pairs: (N, 2)。
Returns:
    dict(``n`` / ``x_min`` / ``x_max`` / ``y_min`` / ``y_max`` /
    ``y_mean`` / ``x_uniform`` / ``x_step``(等間隔のときのみ) /
    ``pearson_r``(N >= 2 かつ両列が定数でないとき))。
Raises:
    ValueError: 形状不正 / 非有限。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [representation_conversion](../../../../examples/representation_conversion.py) — `py -3.11 examples/representation_conversion.py`

## 型が繋がる次の op(`table` を入力に取れる)

[synapse_table_from_table](../entry/synapse_table_from_table.md) · [table_field_image2d](../field/table_field_image2d.md) · [table_field_signal](../field/table_field_signal.md) · [table_field_matrix](../field/table_field_matrix.md) · [table_field_measurement](../field/table_field_measurement.md)

## 同カテゴリ(`pairs`)

[pairs_to_signal](pairs_to_signal.md) · [pairs_to_image2d](pairs_to_image2d.md)

---
*Provenance: reprconv.py — REPRCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
