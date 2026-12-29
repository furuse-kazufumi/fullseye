---
op: drop_contact_angles
dim: optics
category: liquid_shape
in: points × any
out: table
gpu: なし
examples: [drop_contact_angle]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# drop_contact_angles — OPTICS `liquid_shape` op

- **データ種**: `points × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.drop_contact_angles(points_rc_px, baseline, fit_height_px=None, method='circle', order=2)` (実装を直接呼ぶなら `import dropshape; dropshape.drop_contact_angles(points_rc_px, baseline, fit_height_px=None, method='circle', order=2)`、台帳から引くなら `opsoptics.get("drop_contact_angles")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

滴の左右の接触角を、それぞれの側の輪郭だけから求める(接線法)。

Left and right contact angles from the outline near each contact point (tangent method) -> dict.

For a drop that is not axially symmetric (a tilted stage, an uneven or contaminated surface) the two sides differ, and
an axisymmetric fit cannot show it. Here each side is fitted on its own, on its points within ``fit_height_px`` above
the baseline (default: a fifth of the drop's height, at least 15 px). ``method="circle"`` (default) fits a circle to
them (it follows a side that bulges out above 90 deg) and takes its tangent where it meets the baseline;
``method="polynomial"`` writes the position along the baseline as a polynomial of the height (``order`` 1 to 3; above
90 deg the band stops at 0.6 of the height of the widest point) and takes the slope at height 0. The angle is
measured inside the liquid. Gravity bends the side away from a circle: on an exact 5 uL water drop the circle's own
error is below 0.1 deg up to 110 deg and about 0.3 deg at 140 deg; the polynomial's is up to about 3 deg. Where the
drop is symmetric, :func:`drop_shape_fit` is the more accurate of the two (it uses the whole outline). ``baseline`` is a row (a level surface) or two points ((row, col), (row, col)) on the surface
(a tilted stage); the angles are then measured against that line.

Returns ``left_deg`` and ``right_deg`` (the left side is the one with the smaller column after the baseline is turned
level), ``mean_deg``, ``difference_deg`` (right minus left), ``left_contact_rc_px`` / ``right_contact_rc_px``, ``baseline_angle_deg``
(counterclockwise on the screen), ``n_points_left`` / ``n_points_right`` and ``rms_residual_px``.

Raises ValueError when a side has fewer than ``order + 3`` points in the fitted band, when the points are not finite,
or for an order outside 1 to 3.

Example::

    import numpy as np
    import dropshape

    t = np.radians(np.linspace(-110.0, 110.0, 400))           # a circle that meets the surface at 110 degrees
    pts = np.column_stack([300.0 - 100.0 * (np.cos(t) - np.cos(t[0])), 200.0 + 100.0 * np.sin(t)])
    c = dropshape.drop_contact_angles(pts, 300.0)
    assert abs(c["left_deg"] - 110.0) < 0.1 and abs(c["right_deg"] - 110.0) < 0.1

## ファミリ共通の入力契約(fail-closed)

optics の全 op は入力を検証してから計算する(黙って通さない):

- **単位は引数名に埋め込む** — `_mm` / `_um` / `_deg` / `_mrad`。mm と µm の取り違えは crash ではなく「もっともらしく間違った答え」なので、名前で防ぐ。大きさから単位を推測する処理は一切しない。
- **文字列は `ValueError`** — `float('50')` は成功してしまうため、未パースの設定値が長さとして通り抜ける(実測: `thin_lens('50', '200')` がもっともらしい 66.667 mm を返していた)。bool も `True == 1` の暗黙昇格として拒否。
- **complex / masked array は `ValueError`**(実数枠のみ。虚部の無言切り捨て・マスク剥がしを拒否)。**NaN/Inf は全入力で `ValueError`**。ただし宣言された欠測を除く: `bottle_fit_from_pattern` の `u_map` は測れなかった画素を NaN で受け取る(∞ は拒否)。
- **0 除算とその親戚を名指しで拒否**: 焦点距離 0・曲率半径 0・屈折率 <= 0・不透明な開口(全 0 なので正規化が 0/0)・総和 <= 0 の PSF・S0 = 0 の Stokes ベクトル・物体が前側焦点にある(像が無限遠)。
- **非有限を返すのは 2 op だけ、しかも契約として明記**: `depth_of_field` の過焦点距離以遠の `far_mm = inf`(それが過焦点距離の定義)と `gaussian_beam` のウエストでの `wavefront_radius_mm = inf`(平面波面の曲率半径)。どちらも有限の相棒(`far_is_infinite` / `curvature_per_mm`)を併せて返す。**それ以外の無言 NaN/Inf は内部で検出して `ValueError`** —「float64 が溢れた」と「答えが無限大」は別の主張なので、後者の顔で前者を返さない。ただし宣言された欠測を除く: `bottle_background_map` は光線が使えない画素(全反射など)の `u_mm` を NaN で返し、`valid` マスクと本数を併せて返す。
- **サイズ上限**: 生成格子は `optics.MAX_GRID`(4096)、供給された場/PSF/開口は `optics.MAX_FIELD_ELEMENTS`(2^24)、ABCD 素子列は `optics.MAX_SYSTEM_ELEMENTS`(1024)、Zernike は `MAX_ZERNIKE_TERMS`(512)/ `MAX_ZERNIKE_ORDER`(40)/ `MAX_ZERNIKE_BASIS`(2^25)。小さな引数から巨大な内部確保が起きる経路(実測: n_max=40 × 4096² で 108 GB)を fail-closed で塞ぐ。
- **物理的に不可能な状態も拒否**: 偏光度 > 1 の Stokes ベクトル、負の透過率、負の強度、n-|m| が奇数などの不正な Zernike 添字。

## 詳しい使い方ガイド

- [optics_imaging ファミリ ガイド](../guides/optics_imaging.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [drop_contact_angle](../../../../examples/drop_contact_angle.py) — `py -3.11 examples/drop_contact_angle.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](../imaging/wavefront_stats.md) · [sfr_from_edge](../imaging/sfr_from_edge.md) · [grow_surface](../grown_surface/grow_surface.md) · [surface_image](../grown_surface/surface_image.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md)

## 同カテゴリ(`liquid_shape`)

[drop_profile](drop_profile.md) · [drop_shape_fit](drop_shape_fit.md) · [drop_baseline_detect](drop_baseline_detect.md)

---
*Provenance: dropshape.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
