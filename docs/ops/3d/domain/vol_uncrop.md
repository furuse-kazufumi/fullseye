---
op: vol_uncrop
dim: 3d
category: domain
in: voxel
out: voxel
gpu: なし
examples: [roi_domain_boundary]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# vol_uncrop — 3D `domain` op

- **データ種**: `voxel` → `voxel`
- **呼び出し**: `import fullseye as fs; fs.ledger.vol_uncrop(part, offset, shape, fill=0.0)` (実装を直接呼ぶなら `import volops; volops.vol_uncrop(part, offset, shape, fill=0.0)`、台帳から引くなら `ops3d.get("vol_uncrop")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Paste a cropped sub-volume back into the full frame (inverse of :func:`vol_crop_domain`).

*part* is placed at voxel *offset* ``(z0, y0, x0)`` inside a new
``(D, H, W)`` float64 volume of the given *shape*, everything else set to
*fill* (the 2-D ``full_domain`` restoration, made explicit — the cropped
result must land at exactly the coordinates it came from). The part must fit
entirely inside *shape* at *offset*; anything else raises ``ValueError``
rather than silently clipping data. *offset* and *shape* must be whole
voxel counts (a fractional value is rejected, never truncated — a silent
``int(1.5) -> 1`` would shift the data one voxel with no warning), and
*fill* must be a finite number: every operator in this module refuses
NaN/Inf voxels, so a non-finite fill would produce a volume nothing
downstream will accept.

Empty input (``part`` with 0 elements) raises ``ValueError``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [roi_domain_boundary](../../../../examples_3d/roi_domain_boundary.py) — `py -3.11 examples_3d/roi_domain_boundary.py`

## 型が繋がる次の op(`voxel` を入力に取れる)

[voxel_to_mips](../transform/voxel_to_mips.md) · [voxel_to_mesh](../transform/voxel_to_mesh.md) · [signed_distance_field](../transform/signed_distance_field.md) · [to_points](../transform/to_points.md) · [sobel3d](../feature/sobel3d.md) · [hessian3d](../feature/hessian3d.md) · [curvature_maps](../feature/curvature_maps.md) · [edt_jfa](../feature/edt_jfa.md)

## 同カテゴリ(`domain`)

[vol_reduce_domain](vol_reduce_domain.md) · [vol_bounding_box](vol_bounding_box.md) · [vol_crop_domain](vol_crop_domain.md) · [vol_tiled_map](vol_tiled_map.md)

---
*Provenance: volops.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
