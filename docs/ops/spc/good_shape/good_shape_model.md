---
op: good_shape_model
dim: spc
category: good_shape
in: any
out: table
gpu: なし
examples: [good_shape_drift, good_shape_from_pictures]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# good_shape_model — SPC `good_shape` op

- **データ種**: `any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.good_shape_model(shapes, *, n_components='cv', max_components=None, prior_df=5, closed=None, suspects='set_aside')` (実装を直接呼ぶなら `import goodshape; goodshape.good_shape_model(shapes, *, n_components='cv', max_components=None, prior_df=5, closed=None, suspects='set_aside')`、台帳から引くなら `opsspc.get("good_shape_model")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Learn how good parts vary in shape from 10 or more of them (outlines or point sets, the points in correspondence).

``shapes`` is ``(N, M, 2)`` outlines or ``(N, M, 3)`` point sets; :func:`good_shape_outline` makes points correspond.
Parts are aligned by rotation and translation, not size, so a part that is only larger stays visible.
``n_components``: ``"cv"`` (the fewest that predict what was left out within one standard error of the best) or a
number. ``max_components``: the most to try. ``prior_df``: how many parts' worth the typical spread counts at each
point. ``closed``: an outline is a closed curve (default True in 2-D); then only the difference across it counts.
``suspects``: ``"set_aside"`` leaves out good parts that the others do not explain and names them; ``"keep"`` says that they
are good. Refused: fewer than 10 parts, outlines whose first point or direction differs.

Returns a table: ``mean``, ``components``, ``variance``, ``n_components``, ``point_sd``, ``suspects`` (indices),
``n_parts`` (used), ``loo_score`` (each part, left out, as a share of the limit at 1 %), ``limits``, ``notes``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [good_shape_drift](../../../../examples/good_shape_drift.py) — `py -3.11 examples/good_shape_drift.py`
- [good_shape_from_pictures](../../../../examples/good_shape_from_pictures.py) — `py -3.11 examples/good_shape_from_pictures.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`good_shape`)

[good_shape_outline](good_shape_outline.md) · [good_shape_inspect](good_shape_inspect.md) · [good_shape_calibrate](good_shape_calibrate.md) · [good_shape_drift](good_shape_drift.md)

---
*Provenance: goodshape.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
