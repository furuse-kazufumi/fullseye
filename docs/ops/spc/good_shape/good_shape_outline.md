---
op: good_shape_outline
dim: spc
category: good_shape
in: any
out: pairs
gpu: なし
examples: [good_shape_from_pictures]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# good_shape_outline — SPC `good_shape` op

- **データ種**: `any` → `pairs`
- **呼び出し**: `import fullseye as fs; fs.ledger.good_shape_outline(contour, reference=None, *, n_points=120)` (実装を直接呼ぶなら `import goodshape; goodshape.good_shape_outline(contour, reference=None, *, n_points=120)`、台帳から引くなら `opsspc.get("good_shape_outline")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Bring a closed contour to points that correspond to those of a reference: same number, first point, direction.

``contour`` is ``(K, 2)``, in order along the outline, first point anywhere, in either direction, or the contours of
``threshold_sub_pix`` / ``gen_contour_region_xld`` as they are (the one around the largest area is taken; refused when the edge
of the picture cuts it). With one gap far longer than all others it is refused as open, unless the first point is repeated
at the end. ``reference`` is the outline of the first good part, as this
function returned it, or a model of :func:`good_shape_model`; without it ``n_points`` points are taken at equal
distances. With it, each point is where the contour crosses the normal of the reference's point, so that a notch does not
shift the points after it. Where no crossing is near, the nearest point of the contour is taken. Returns
``(M, 2)`` in the contour's own position and size. A mirrored part stays mirrored. A defect narrower than the distance
of two points can fall between them: take ``n_points`` so that the smallest defect to be found covers two or more.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [good_shape_from_pictures](../../../../examples/good_shape_from_pictures.py) — `py -3.11 examples/good_shape_from_pictures.py`

## 型が繋がる次の op(`pairs` を入力に取れる)

[drift_audit_check](../drift/drift_audit_check.md) · [good_shape_model](good_shape_model.md) · [good_shape_inspect](good_shape_inspect.md)

## 同カテゴリ(`good_shape`)

[good_shape_model](good_shape_model.md) · [good_shape_inspect](good_shape_inspect.md) · [good_shape_calibrate](good_shape_calibrate.md) · [good_shape_drift](good_shape_drift.md)

---
*Provenance: goodshape.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
