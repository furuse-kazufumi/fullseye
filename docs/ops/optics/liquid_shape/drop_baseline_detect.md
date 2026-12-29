---
op: drop_baseline_detect
dim: optics
category: liquid_shape
in: points
out: table
gpu: なし
examples: [drop_contact_angle]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# drop_baseline_detect — OPTICS `liquid_shape` op

- **データ種**: `points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.drop_baseline_detect(outline_rc_px, min_turn_deg=20.0)` (実装を直接呼ぶなら `import dropshape; dropshape.drop_baseline_detect(outline_rc_px, min_turn_deg=20.0)`、台帳から引くなら `opsoptics.get("drop_baseline_detect")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

滴と台への映り込みを合わせた輪郭の 2 つの角から、台の線(基準線)を見つける。

The baseline of a sessile drop from the closed outline of the drop and its mirror image in the surface -> dict.

On a shiny or flat surface the camera sees the drop and its reflection, and their joint outline has a sharp corner
at each contact point. ``outline_rc_px`` is that outline as an ordered closed curve (row, col), as a contour
tracer returns it. The two corners with the largest turn (each above ``min_turn_deg``, one on each side of the
outline's centre column; outwards below 90 deg, inwards above) are the contact points. Near 90 deg the outline turns
by 2 |90 - theta| there and the corner fades: then pass the baseline yourself; the line through them is the baseline, level or tilted. The corner
is refined to the crossing of straight lines fitted to the outline just above and just below it.

Returns ``baseline_rc_px`` (the two contact points, left first, usable as ``baseline`` in :func:`drop_contact_angles`
and :func:`drop_shape_fit`), ``baseline_angle_deg`` (counterclockwise on the screen), ``turn_deg`` (the two
corners) and ``margin_deg`` (by how much the weaker corner turns more than ``min_turn_deg``). Raises ValueError for fewer than 20 points, points that are not finite, an open curve
(an outline that runs on along a dark stage), or when a side has no corner that
turns by ``min_turn_deg``.

Example::

    import numpy as np
    import dropshape

    t = np.radians(np.linspace(-60.0, 60.0, 200))              # a cap at 60 degrees and its mirror image in row 300
    up = 100.0 * (np.cos(t) - 0.5)
    col = 200.0 + 100.0 * np.sin(t)
    ring = np.vstack([np.column_stack([300.0 - up, col]), np.column_stack([300.0 + up, col])[::-1]])
    b = dropshape.drop_baseline_detect(ring)
    assert abs(b["baseline_rc_px"][0][0] - 300.0) < 0.5 and abs(b["baseline_angle_deg"]) < 0.1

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

[drop_profile](drop_profile.md) · [drop_shape_fit](drop_shape_fit.md) · [drop_contact_angles](drop_contact_angles.md)

---
*Provenance: dropshape.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
