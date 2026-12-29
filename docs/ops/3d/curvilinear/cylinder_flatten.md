---
op: cylinder_flatten
dim: 3d
category: curvilinear
in: image2d
out: table
gpu: なし
examples: [label_flatten_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# cylinder_flatten — 3D `curvilinear` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cylinder_flatten(image, K, axis_point_mm, axis_dir_mm, radius_mm, *, mm_per_px, phi_range_deg=None, s_range_mm=None, dist=None, max_obliquity_deg=70.0, min_sampling=0.5, detail_mm=None, fill=nan)` (実装を直接呼ぶなら `import labelflatten; labelflatten.cylinder_flatten(image, K, axis_point_mm, axis_dir_mm, radius_mm, *, mm_per_px, phi_range_deg=None, s_range_mm=None, dist=None, max_obliquity_deg=70.0, min_sampling=0.5, detail_mm=None, fill=nan)`、台帳から引くなら `ops3d.get("cylinder_flatten")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

写真に写った円柱のラベルを、1 画素の mm が一定の平らな絵に開く。

Open the cylinder in *image* flat -> dict. Give the result's ``image`` to the readers of text, bar codes and QR
codes, to comparison with a good label, or to measuring: 1 px is ``mm_per_px`` everywhere.

The rows run along ``axis_dir_mm``: the opposite direction gives the picture turned by 180 degrees.
``phi_range_deg``: the angles round the axis to open (0 faces the camera, growing to the right in
the photo when ``axis_dir_mm`` points down it). ``None``: as far as ``max_obliquity_deg``
allows. ``s_range_mm``: the lengths along the axis from ``axis_point_mm`` (``None``: all that is in the photo along
the line facing the camera; ``s_range_mm`` of :func:`cylinder_from_edges` is the length its edges cover).
``detail_mm``: the narrowest bar or stroke to be read; flag 2 then marks where the photo has fewer than 2 pixels
across it, whatever ``mm_per_px`` is. ``fill`` sets the value of unseen pixels (default NaN). For code or text
readers, crop to seen pixels or give a finite ``fill`` in the output scale. For ``uint8`` or ``uint16`` photos,
``fill=1.0`` is white. Float photos keep their scale.
文字やコードを読む前に、見えている範囲に切り出すか、出力の尺度で有限の ``fill`` を指定する。
``uint8`` と ``uint16`` の写真では ``fill=1.0`` が白になる。
``photo_px_per_mm`` is how finely the photo saw each place, in its worst direction. Returns ``image`` (rows: along the axis, columns: round it), ``s_mm``,
``arc_mm``, ``obliquity_deg``, ``image_px_per_flat_px``, ``flags``, ``mm_per_px``, ``image_rc`` (where each flat pixel came
from), ``radius_mm``, ``notes`` and ``checked``.

呼び出し例 / call example::

    import numpy as np
    import labelflatten
    K = [[1500, 0, 320], [0, 1500, 240], [0, 0, 1]]
    photo = np.random.default_rng(0).random((480, 640))
    flat = labelflatten.cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.2, detail_mm=0.4)
    assert flat["image"].shape == flat["flags"].shape

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [label_flatten_inspect](../../../../examples_3d/label_flatten_inspect.py) — `py -3.11 examples_3d/label_flatten_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`curvilinear`)

[polar_unwrap](polar_unwrap.md) · [cylinder_unwrap](cylinder_unwrap.md) · [cylinder_from_edges](cylinder_from_edges.md) · [surface_from_edges](surface_from_edges.md) · [cone_flatten](cone_flatten.md) · [cylinder_stitch](cylinder_stitch.md) · [fit_zernike](fit_zernike.md)

---
*Provenance: labelflatten.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
