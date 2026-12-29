---
op: cad_compare_photo
dim: 3d
category: part_stress
in: image2d × image2d × table
out: table
gpu: なし
examples: [cad_stress_photo]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# cad_compare_photo — 3D `part_stress` op

- **データ種**: `image2d × image2d × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.cad_compare_photo(photo_before, photo_after, calculation, *, mm_per_px, origin_px, region=None, still_photos=None, measured_load_n=None, y_up=False, noise_pairs=8, seed=0) -> 'dict'` (実装を直接呼ぶなら `import cadphoto; cadphoto.cad_compare_photo(photo_before, photo_after, calculation, *, mm_per_px, origin_px, region=None, still_photos=None, measured_load_n=None, y_up=False, noise_pairs=8, seed=0) -> 'dict'`、台帳から引くなら `ops3d.get("cad_compare_photo")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

計算した変位で荷重前の写真を動かし、実物の写真と同じ測定に通して比べ、写真で見える違いがあるかを雑音から決めた線で答える。

Compare a stress calculation with photographs of the real part before and under load, both through the same measurement.

The photograph without load is moved by the calculated displacement and then measured like the real one (:func:`fullseye.dic_displacement`), so that the errors
of the measurement are on both sides.  Shift and turn of the camera or the part are taken out first, as a real turn; brightness and contrast are matched.  The
limit above which a difference counts as seen comes from repeated noise, and from unloaded photographs where they are noisier, **before** the real difference is looked at; it cannot
be set by the caller.  Of 126 simulated pairs with a right calculation (turned up to 5 degrees, shifted by up to 12 pixels, other light and patterns) none was
reported, so the rate of false reports is below about 2.4 %; ``strain_ratio`` was off by up to 1.5 %.

★A difference that is not seen is not a proof: wrong supports far from the picture leave no trace in it, factors of load, Young's modulus and thickness can
cancel, and the largest stress at an edge lies where the measurement cannot look (20 pixels from the edge of the part and of the picture).

Args:
    photo_before: grey picture without load.  The part needs a fine random pattern.
    photo_after: grey picture under load, same camera and size.
    calculation: result of :func:`cad_solve_stress`, or ``{"nodes_mm": (n, 2 or 3), "displacement_mm": (n, 2 or 3)}``, or a CSV file of any other program
        with the columns ``x, y, ux, uy`` (``z`` too for a solid: the face with the largest z is the seen one), in mm.
    mm_per_px: size of a pixel on the part.
    origin_px: ``(column, row)`` of the calculation's point (0, 0) in the picture.
    region: true where the part is in ``photo_before``.  Default: everywhere inside the calculation; when that comes without ``elements``, holes are filled, so give it
        when there are holes.  Without it a part that is larger than the calculation is not noticed.
        Where the part is in ``photo_after`` is found from the calculation and the movement.
    still_photos: at least 3 more pictures without load.  They widen the limit where the camera is noisier than the even noise that is added
        ``noise_pairs`` times in the strength found in the pictures; they never narrow it.  The part does not move between them, so the error of reading
        between the pixels is not in them (0 without movement, 14 to 21 microstrain at a quarter of a pixel): alone they blamed a right calculation in one of
        four cases.  In 240 simulated pairs with a right calculation 3, 5 and 10 pictures, and none, blamed 0 (below 1.3 %).
        荷重なしの写真(3 枚以上)。カメラの雑音が、写真から求めた一様な雑音より大きい所でだけ限りを広げる。狭めることはない。枚数を増やしても見つけやすくはならない。
    measured_load_n: the force read from the machine.  Without it the size of the stress is not checked, whatever the picture shows.
    y_up: true when y of the calculation runs up in the picture.
    noise_pairs: repetitions for the limit, at least 4.
    seed: start of the random numbers.

Returns:
    ``difference_seen`` (bool) and ``answer`` (the same in words, with the share of the part it holds for); ``largest_difference`` and ``limit`` (in units of the noise of a square of about 100 x 100 pixels), ``limit_from``, ``limit_samples``; ``squares`` (3, rows,
    columns: xx, yy, xy; each is half a square further than the one before); ``strain_photo``, ``strain_calculation``, ``strain_difference`` (3, rows, columns; NaN where ``usable`` is false), ``usable`` (pixels that may be
    compared), ``measured_share`` (how much of the part inside its edges was compared; the part is ``region``, whether the calculation reaches it or not),
    ``outside_share`` (how much of it has no calculation), ``not_compared`` (those pixels), ``noise_strain`` (3, for one pixel), ``smallest_strain`` (3: the
    mean difference over one square that reaches the limit); ``strain_ratio`` (photo / calculation; NaN when the calculated strain is too small to tell) with ``strain_ratio_noise``; ``stress_photo_mpa``, ``stress_calculation_mpa``
    and ``stress_difference_mpa`` (von Mises in plane stress, when the calculation brings ``young_mpa`` and ``poisson``); ``stress_size_checked`` and ``stress_size_reason``;
    ``load_ratio``; ``shift_px``, ``turn_deg``; ``notes``.

Raises:
    ValueError: pictures of different size, a calculation that does not reach the picture, photographs that do not match each other, fewer than 3 still photographs, or no usable place left.

呼び出し例 / call example::

    import numpy as np
    import cadphoto
    from scipy import ndimage
    rng = np.random.default_rng(0)
    a = ndimage.gaussian_filter(rng.random((300, 400)), 1.8)
    a = (a - a.min()) / np.ptp(a)
    b = ndimage.shift(a, (0.3, 0.2), order=5, mode="mirror")                       # moved, not strained
    x, y = np.meshgrid(np.linspace(-1, 21, 12), np.linspace(-1, 16, 9))
    still = {"nodes_mm": np.column_stack([x.ravel(), y.ravel()]), "displacement_mm": np.zeros((x.size, 2))}
    r = cadphoto.cad_compare_photo(a + 0.01 * rng.standard_normal(a.shape), b + 0.01 * rng.standard_normal(a.shape), still, mm_per_px=0.05, origin_px=(0, 0), noise_pairs=4)
    assert not r["difference_seen"] and not r["stress_size_checked"]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cad_stress_photo](../../../../examples_3d/cad_stress_photo.py) — `py -3.11 examples_3d/cad_stress_photo.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](cad_solve_stress.md)

## 同カテゴリ(`part_stress`)

[cad_read_step](cad_read_step.md) · [cad_solve_stress](cad_solve_stress.md)

---
*Provenance: cadphoto.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
