---
op: vol_local_thickness
dim: 3d
category: feature
in: voxel
out: voxel
gpu: なし
examples: [ct_porosity_and_fibre_morphometry]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# vol_local_thickness — 3D `feature` op

- **データ種**: `voxel` → `voxel`
- **呼び出し**: `import fullseye as fs; fs.ledger.vol_local_thickness(vol_binary, spacing=None, max_radius=None)` (実装を直接呼ぶなら `import volops; volops.vol_local_thickness(vol_binary, spacing=None, max_radius=None)`、台帳から引くなら `ops3d.get("vol_local_thickness")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Local thickness map of a voxel volume, estimated from inscribed balls.

The ideal local thickness is the diameter of the largest inscribed ball
covering a foreground voxel. This implementation measures EDT distances to
background voxel centres and uses radius steps of ``min(spacing)``. It
paints the discrete balls largest first and clips to the foreground.
真の局所肉厚はその点を覆う最大内接球の直径。この実装では背景ボクセルの中心までの
距離を使い、最小ピッチ刻みの離散球で近似する。

★**Distinct from ``vol_wall_thickness``**, which walks a single probe segment
``p0 -> p1`` and returns a list of crossings.  This one is a *volume*, so the
thickness of every feature is available at once and can be histogrammed.

Pass *spacing* ``(sz, sy, sx)`` (or a :class:`volio.VolumeMeta`) and the
result is in **millimetres**; otherwise in voxels.  *max_radius* caps the
search (in the same units); leave it ``None`` to derive it from the largest
distance actually present, which costs one pass more but never saturates.
The border of the volume is not background: a feature that touches it reads thicker than it is, and the
values of a volume without background mean nothing. Pad with one voxel of 0 to measure with a background
outside. / 体積の端は背景とみなさない。端に触れる形は太く出る。外を背景とするには 0 を 1 ボクセル足す。

**Sampling bias / 標本化の偏り.** Measured peak diameters for isolated masks
in the 1.4.x convention (ball centres shifted by half a voxel on each axis
for the between-voxel cases) / 単独マスクの最大径の実測値（中間は各軸を半ボクセルずらした）:

| Geometry / 形状 | Nominal / 公称 | Measured / 実測 |
| --- | --- | --- |
| Odd cubes and flat slabs / 奇数の立方体・平板 | 1, 3, 5, 9, 15 | 2, 4, 6, 10, 16 voxels |
| Even cubes and slabs / 偶数の立方体・平板 | 4 | 4 voxels |
| Ball, on voxel / 球、格子中心 | 3, 5, 9 | 2, 4, 8 voxels |
| Ball, on voxel / 球、格子中心 | 10, 11, 16 | 10, 10, 16 voxels |
| Ball, between voxels / 球、格子中間 | 10, 11, 16 | 8, 8, 14 voxels |
| Slab, 2 mm thin-axis pitch / 平板 | 6, 8 | 8, 8 mm |
| Cube, (2, 1, 1) mm pitch / 立方体 | 3 | 4 mm |

Odd axis-aligned widths gain one voxel of the thin axis in these examples;
even widths are unchanged. Use one voxel as a nominal uncertainty and report
the pitch. Curved, shifted or tilted features can miss by more. Threshold
bias, a cropped feature and a radius cap can introduce additional error.
軸に平行な奇数幅は薄い方向に 1 ボクセル太く出て、偶数幅は上の例では変わらない。
1 ボクセルは不確かさの目安であり、曲面・位置ずれ・傾斜では差がさらに大きくなる。

Returns a ``(D, H, W)`` float64 volume, 0 on the background.

Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [ct_porosity_and_fibre_morphometry](../../../../examples_3d/ct_porosity_and_fibre_morphometry.py) — `py -3.11 examples_3d/ct_porosity_and_fibre_morphometry.py`

## 型が繋がる次の op(`voxel` を入力に取れる)

[voxel_to_mips](../transform/voxel_to_mips.md) · [voxel_to_mesh](../transform/voxel_to_mesh.md) · [signed_distance_field](../transform/signed_distance_field.md) · [to_points](../transform/to_points.md) · [sobel3d](sobel3d.md) · [hessian3d](hessian3d.md) · [curvature_maps](curvature_maps.md) · [edt_jfa](edt_jfa.md)

## 同カテゴリ(`feature`)

[sobel3d](sobel3d.md) · [hessian3d](hessian3d.md) · [curvature_maps](curvature_maps.md) · [edt_jfa](edt_jfa.md) · [edt_jfa_vector](edt_jfa_vector.md) · [vol_frangi](vol_frangi.md) · [vol_local_std](vol_local_std.md) · [vol_orientation_coherence](vol_orientation_coherence.md)

---
*Provenance: volops.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
