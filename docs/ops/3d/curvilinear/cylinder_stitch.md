---
op: cylinder_stitch
dim: 3d
category: curvilinear
in: table
out: table
gpu: なし
examples: [label_flatten_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# cylinder_stitch — 3D `curvilinear` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cylinder_stitch(flats, turns_deg, *, max_shift_px=1.5, search_deg=8.0)` (実装を直接呼ぶなら `import labelflatten; labelflatten.cylinder_stitch(flats, turns_deg, *, max_shift_px=1.5, search_deg=8.0)`、台帳から引くなら `ops3d.get("cylinder_stitch")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

回転台で回しながら撮った円柱の平らな絵を 1 周につなぎ、重なりのずれを画素で測る。

Join flat pictures of one cylinder taken as it turned (a turntable) into one turn round -> dict.

``flats``: results of :func:`cylinder_flatten` with the same ``s_mm`` and pixel size; ``turns_deg``: how far
the part had turned when each was taken, positive when the side facing the camera moved the way ``arc_mm`` grows: to the
right in the photo for an axis that runs down (counter-clockwise seen from the top of an upright part), **up** in the photo
for a lying part whose axis runs to the right. When only the opposite sign fits, a note says so. Each pixel of
the full turn takes the photo that saw it least obliquely among those with flag 0 (or, failing that, the
lowest flag). Returns ``image``, ``arc_mm`` (-pi R .. pi R), ``source`` (which photo, -1 none), ``flags``,
``obliquity_deg``, ``overlaps``, ``overlap_rms`` and ``notes``.

``overlaps`` checks the turns and the axis: for each two photos that share a part, how far the second's print lies
from the first's there, by correlation, so contrast and light do not matter: ``shift_px`` and ``shift_mm`` (along
the axis, round it), ``turn_off_deg`` (how much too large the second photo's turn is, relative to the
first's), ``match`` (the correlation; None where the shared part is too small) and ``pixels``. A note names every shift above ``max_shift_px``.
The shift along the axis is None when the print there is bars along it. Where no shift can be told (a shared part of a few pixels, no print there, a print that repeats, a shift past ``search_deg`` round the axis),
``shift_px`` is ``None`` and ``why_not`` says so. ``overlap_rms`` is the plain grey difference (None without
a shared part); it grows with the print's contrast, so it has no limit of its own.
A wrong turn is read to 0.05 degrees up to 0.9 degrees per column (``mm_per_px`` over the radius) with the axis known; at
2 degrees per column it can be 0.3 off, and an axis taken from the edges adds its own error (0.1 in the worked example).

呼び出し例 / call example::

    import numpy as np
    import labelflatten
    K = [[1500, 0, 320], [0, 1500, 240], [0, 0, 1]]
    photo = np.random.default_rng(0).random((480, 640))
    flats = [labelflatten.cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.5, s_range_mm=(-10, 10))
             for _ in range(3)]
    label = labelflatten.cylinder_stitch(flats, (0, 120, 240))
    assert label["image"].shape[1] == len(label["arc_mm"])

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [label_flatten_inspect](../../../../examples_3d/label_flatten_inspect.py) — `py -3.11 examples_3d/label_flatten_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`curvilinear`)

[polar_unwrap](polar_unwrap.md) · [cylinder_unwrap](cylinder_unwrap.md) · [cylinder_from_edges](cylinder_from_edges.md) · [surface_from_edges](surface_from_edges.md) · [cylinder_flatten](cylinder_flatten.md) · [cone_flatten](cone_flatten.md) · [fit_zernike](fit_zernike.md)

---
*Provenance: labelflatten.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
