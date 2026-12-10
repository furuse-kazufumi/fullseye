---
op: lf_subaperture
dim: lightfield
category: views
in: lightfield
out: image2d
gpu: なし
examples: [lightfield_depth, poc_compound_eye]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# lf_subaperture — LIGHTFIELD `views` op

- **データ種**: `lightfield` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.lf_subaperture(lf, v=0, u=0)` (実装を直接呼ぶなら `import lightfield; lightfield.lf_subaperture(lf, v=0, u=0)`、台帳から引くなら `opslightfield.get("lf_subaperture")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

One sub-aperture view — the image seen through one point of the pupil.

Returns a copy of ``L[v, u]`` as a plain ``(H, W)`` 2-D image, so every
other fullseye image operator applies to it unchanged. Indices are
**not** wrapped: a negative or out-of-range index is a ``ValueError``, not a
silent Python wrap-around to the opposite corner of the pupil (which is the
single easiest way to get a mirrored disparity sign downstream).

**Raises** ``ValueError``: *lf* not a valid light field, and *v* / *u* not
an int in ``[0, V)`` / ``[0, U)``.

## 詳しい使い方ガイド

- [lightfield_depth ファミリ ガイド](../guides/lightfield_depth.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [lightfield_depth](../../../../examples/lightfield_depth.py) — `py -3.11 examples/lightfield_depth.py`
- [poc_compound_eye](../../../../examples/poc_compound_eye.py) — `py -3.11 examples/poc_compound_eye.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[lf_from_mla](../decode/lf_from_mla.md) · [lf_disparity_to_depth](../depth/lf_disparity_to_depth.md) · [lf_all_in_focus](../depth/lf_all_in_focus.md)

## 同カテゴリ(`views`)

[lf_center_view](lf_center_view.md) · [lf_views](lf_views.md) · [lf_epi](lf_epi.md)

---
*Provenance: lightfield.py — LIGHTFIELD operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
