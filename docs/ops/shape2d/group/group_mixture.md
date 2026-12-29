---
op: group_mixture
dim: shape2d
category: group
in: table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# group_mixture — SHAPE2D `group` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.group_mixture(table: 'Any', k: 'int', *, names: 'Union[str, Iterable[str], None]' = None, periods: 'Optional[Mapping[str, float]]' = None, starts: 'int' = 5, seed: 'int' = 0) -> 'dict'` (実装を直接呼ぶなら `import grouping; grouping.group_mixture(table: 'Any', k: 'int', *, names: 'Union[str, Iterable[str], None]' = None, periods: 'Optional[Mapping[str, float]]' = None, starts: 'int' = 5, seed: 'int' = 0) -> 'dict'`、台帳から引くなら `opsshape2d.get("group_mixture")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Put the rows of a table into k groups that may be long, tilted or overlap (mixture of normal distributions).

Each group has its own size and shape, so units do not matter and there is no ``scale``. ``sureness`` is the probability
of the group. Crescents, rings and stray rows do not fit a normal distribution: use ``group_density`` there. It needs
clearly more rows per group than columns.

Parameters
----------
table, k, names, periods, starts, seed
    As in ``group_kmeans``, which gives the starts. An empty input (no rows) is refused with ValueError. With more than
    50000 rows the distributions are fitted to 50000 of them.

Returns
-------
dict
    As ``group_kmeans``, without ``within``.

Examples
--------
    >>> import numpy as np
    >>> t = np.linspace(-1, 1, 50)
    >>> two = np.r_[np.c_[9 * t, 0.1 * np.sin(99 * t)], np.c_[9 * t, 2 + 0.1 * np.cos(77 * t)]]
    >>> [len(set(group_mixture(two, 2)["label"][s].tolist())) for s in (slice(0, 50), slice(50, 100))]
    [1, 1]

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[from_xld](../descriptor/from_xld.md) · [select_rows](../select/select_rows.md) · [group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_count](group_count.md) · [group_assign](group_assign.md)

## 同カテゴリ(`group`)

[group_kmeans](group_kmeans.md) · [group_density](group_density.md) · [group_count](group_count.md) · [group_assign](group_assign.md) · [group_pixels](group_pixels.md) · [group_labelimage](group_labelimage.md) · [group_label_convert](group_label_convert.md)

---
*Provenance: grouping.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
