---
op: vol_granulometry
dim: 3d
category: feature
in: voxel
out: measurement
gpu: なし
examples: [ct_porosity_and_fibre_morphometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# vol_granulometry — 3D `feature` op

- **データ種**: `voxel` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.vol_granulometry(vol_binary, radii=None, spacing=None)` (実装を直接呼ぶなら `import volops; volops.vol_granulometry(vol_binary, radii=None, spacing=None)`、台帳から引くなら `ops3d.get("vol_granulometry")`)
- **台帳経由の戻り値**: `fullseye.ledger.vol_granulometry(...)` は**宣言 out 型 `measurement` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が要るときは `fullseye.ledger.vol_granulometry.raw(...)`、または `volops.vol_granulometry` を直接呼ぶ。
  - 本体の返り: `中央径`
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Pore and particle size distribution from the local thickness of voxels.

This approximation to opening granulometry thresholds the
:func:`vol_local_thickness` map at each diameter ``2r``. The fraction of
foreground at or above that diameter gives the size distribution; its
negative increment gives the mass in each interval. Discrete openings can
give different values. For a 3-voxel cube at radii 1, 1.5, 2, this function
gives 1, 1, 1 and discrete ball openings give 0.259, 0.704, 0.

局所肉厚を直径 ``2r`` でしきい値処理し、残る前景の割合を求める。離散球による開処理
とは値が異なり、幅 3 の立方体で半径 1, 1.5, 2 の場合は 1, 1, 1 に対して
開処理では 0.259, 0.704, 0 となる。

**Sampling bias / 標本化の偏り.** Nominal → measured diameter at the
thickest voxel / 最大肉厚の公称値 → 実測値:

| Geometry / 形状 | Nominal / 公称 | Measured / 実測 |
| --- | --- | --- |
| Odd cubes and flat slabs / 奇数の立方体・平板 | 1, 3, 5, 9, 15 | 2, 4, 6, 10, 16 voxels |
| Even cubes and slabs / 偶数の立方体・平板 | 4 | 4 voxels |
| Ball, on voxel / 球、格子中心 | 3, 5, 9 | 2, 4, 8 voxels |
| Ball, on voxel / 球、格子中心 | 10, 11, 16 | 10, 10, 16 voxels |
| Ball, half-voxel shift on all axes / 球、全軸を半ボクセルずらす場合 | 10, 11, 16 | 8, 8, 14 voxels |
| Slab, 2 mm thin-axis pitch / 平板 | 6, 8 | 8, 8 mm |
| Cube, (2, 1, 1) mm pitch / 立方体 | 3 | 4 mm |

*radii* are in the units of *spacing* (millimetres when *spacing* is given,
voxels otherwise); when provided, they must be one-dimensional, finite and
non-negative. Supply radii in ascending order to get non-negative density.
A negative density triggers a warning. Their order and duplicate values are retained for compatibility
with the 1.2.5 result contract.
半径は昇順で渡す。密度が負になったときだけ警告し、指定順と重複はそのまま使う。
Leave it ``None`` for ``min(spacing)``-steps up to the largest thickness
present.  Returns ``{"sizes": [...], "surviving_fraction":
[...], "density": [...], "mean_size": float, "d50": float,
"units": "mm"|"voxel", "diameter_uncertainty": float}``.
Sizes are **diameters** (``2r``). ``diameter_uncertainty`` gives the nominal
one-voxel diameter uncertainty in the same units, using the coarsest pitch
when spacing is anisotropic. Geometry and sampling phase can cause larger
errors, as the shifted balls illustrate.
``diameter_uncertainty`` は直径の不確かさの目安で、同じ単位で 1 ボクセル分
（異方性では最大ピッチ）を返す。形状や標本化の位相によって差はさらに大きくなる。

**Applicability.** (1) A distribution is only as good as the threshold that
made the binary volume — report it.  (2) Features touching the volume border
are truncated and bias the distribution downward; crop or state it.
(3) ``d50`` is the median of foreground local-thickness values; it is not
quantised to or interpolated from the requested radius steps.

HALCON has no granulometry operator.

Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [ct_porosity_and_fibre_morphometry](../../../../examples_3d/ct_porosity_and_fibre_morphometry.py) — `py -3.11 examples_3d/ct_porosity_and_fibre_morphometry.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

[vol_gaussian_psf](../restoration/vol_gaussian_psf.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fresnel_reflectance](../optics/fresnel_reflectance.md) · [snell_angle](../optics/snell_angle.md)

## 同カテゴリ(`feature`)

[sobel3d](sobel3d.md) · [hessian3d](hessian3d.md) · [curvature_maps](curvature_maps.md) · [edt_jfa](edt_jfa.md) · [edt_jfa_vector](edt_jfa_vector.md) · [vol_frangi](vol_frangi.md) · [vol_local_std](vol_local_std.md) · [vol_local_thickness](vol_local_thickness.md)

---
*Provenance: volops.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
