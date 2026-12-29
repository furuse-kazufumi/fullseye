---
op: object_items
dim: blob
category: measure
in: 
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# object_items — BLOB `measure` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.object_items(group: 'str | None' = None, lang: 'str' = 'en', ndim: 'int | None' = None) -> 'dict'` (実装を直接呼ぶなら `import objtable; objtable.object_items(group: 'str | None' = None, lang: 'str' = 'en', ndim: 'int | None' = None) -> 'dict'`、台帳から引くなら `opsblob.get("object_items")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The dictionary of the items that :func:`object_table` measures: meaning, unit, range and smallest size of each.

Parameters
----------
group : str, optional
    Only this group (``basic``, ``shape``, ``moments``, ``gray``, ``color``, ``texture``, ``pattern``) or this one item.
lang : str
    Language of the definition: ``en``, ``ja``, ``zh``, ``tw``, ``ko``, ``de`` or ``hi``.
ndim : int, optional
    2 or 3: only the items for pictures or for volumes.

Returns
-------
dict
    Columns of equal length: ``name``, ``group``, ``ndim`` (``"2"``, ``"3"`` or ``"2 3"``), ``unit`` ({L} is the length unit), ``range``,
    ``period`` (of an angle; 0 = does not repeat), ``least_pixels`` (smaller regions get no value), ``halcon`` (the name there when the
    definition is the same), ``definition``, and what happens when the part lies in another direction: ``turning`` (``"same"``: only
    the pixels make it swing a little; ``"turns"``: it gets another value, as ``width`` does; ``"follows"``: a place or an angle, it
    moves with the part), ``instead`` (for ``"turns"``: items that say nearly the same and do not turn), ``wobble_10``, ``wobble_30``,
    ``wobble_100``, ``wobble_300`` (for ``"same"``: how far turning and shifting alone moves the value, as a share of it, for a part so
    many pixels long; the largest of seven measured parts, ``nan`` = no guide), ``mirrored`` (the same for a mirrored copy; ``"sign"``:
    the value changes its sign) and ``scaling`` (a copy twice as large has 2 to this power times the value; ``nan`` = no such rule).

Examples
--------
>>> object_items("circularity")["definition"]
['4 pi area / perimeter^2, at most 1: 1 for a disc, pi/4 for a square']

## 詳しい使い方ガイド

- [blob_analysis ファミリ ガイド](../guides/blob_analysis.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`measure`)

[blob_features](blob_features.md) · [object_table](object_table.md)

---
*Provenance: objtable.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
