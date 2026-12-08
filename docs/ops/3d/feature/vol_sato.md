---
op: vol_sato
dim: 3d
category: feature
in: voxel
out: voxel
gpu: あり(許可リスト)
examples: [vessel_metrology]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# vol_sato — 3D `feature` op

- **データ種**: `voxel` → `voxel`
- **呼び出し**: `import fullseye as fs; fs.ledger.vol_sato(vol, scales=(1, 2, 3), black_ridges=False)` (実装を直接呼ぶなら `import volops; volops.vol_sato(vol, scales=(1, 2, 3), black_ridges=False)`、台帳から引くなら `ops3d.get("vol_sato")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(16,777,216 画素)以上で GPU を選ぶ

## 使い方

3-D Sato tubeness — the simpler two-eigenvalue line filter.

Per scale, from eigenvalues in algebraic order ``e1 >= e2 >= e3`` a bright
curvilinear (tube) structure has ``e2, e3 < 0`` and the tubeness is
``sqrt(e2 * e3)`` there (0 elsewhere); ``black_ridges=True`` uses the two most
*positive* eigenvalues for dark tubes. The maximum over scales is normalised
to ``[0, 1]``.

Cheaper and less selective than :func:`vol_frangi` (it does not explicitly
suppress plate- or blob-like structure), but a robust, well-cited tube
detector. Reference: Sato et al., Medical Image Analysis 1998.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [vessel_metrology](../../../../examples_3d/vessel_metrology.py) — `py -3.11 examples_3d/vessel_metrology.py`

## 型が繋がる次の op(`voxel` を入力に取れる)

[voxel_to_mips](../transform/voxel_to_mips.md) · [voxel_to_mesh](../transform/voxel_to_mesh.md) · [signed_distance_field](../transform/signed_distance_field.md) · [to_points](../transform/to_points.md) · [sobel3d](sobel3d.md) · [hessian3d](hessian3d.md) · [curvature_maps](curvature_maps.md) · [edt_jfa](edt_jfa.md)

## 同カテゴリ(`feature`)

[sobel3d](sobel3d.md) · [hessian3d](hessian3d.md) · [curvature_maps](curvature_maps.md) · [edt_jfa](edt_jfa.md) · [edt_jfa_vector](edt_jfa_vector.md) · [vol_frangi](vol_frangi.md) · [vol_local_std](vol_local_std.md) · [vol_local_thickness](vol_local_thickness.md)

---
*Provenance: volops.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
