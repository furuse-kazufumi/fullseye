---
op: bos_measure
dim: optics
category: schlieren
in: image2d × image2d × scalar × scalar × scalar × scalar
out: table
gpu: なし
examples: [air_density_and_vessels]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# bos_measure — OPTICS `schlieren` op

- **データ種**: `image2d × image2d × scalar × scalar × scalar × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.bos_measure(reference, distorted, object_pixel_size_m, depth_m, background_distance_m, background_pixel_size_m, gladstone_dale_m3_kg=0.000226, method='lk', window=15)` (実装を直接呼ぶなら `import bos; bos.bos_measure(reference, distorted, object_pixel_size_m, depth_m, background_distance_m, background_pixel_size_m, gladstone_dale_m3_kg=0.000226, method='lk', window=15)`、台帳から引くなら `opsoptics.get("bos_measure")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

背景の元の画像とゆがんだ画像から、間にある空気の密度の変化を求める(BOS の計測)。

   Density change of the layer from the reference and the distorted image of the background -> dict.

   The shift of the pattern is measured with ``method``: ``"lk"`` (:func:`flow.optical_flow_lk`, ``window`` its
   window, default), ``"hs"`` (:func:`flow.optical_flow_hs`) or ``"piv"`` (:func:`pivops.piv_cross_correlate`, ``window``
   its window, rounded up to an even size of at least 8; the result is on the grid of the window centres). The other
   arguments are those of :func:`bos_synth`.

   Returns ``shift_rc_px`` and ``deflection_rad`` (2, h, w), ``density_change_kg_m3`` (h, w; the density minus its mean
   on the edge of the field, which is taken as the surrounding air; a BOS image fixes the density only up to a
   constant), ``rows_px`` / ``cols_px`` (the centres of the measured grid), ``method`` and ``shift_response`` (the measured shift is given to the reference and measured
   again: the part of it that is read back, near 1 for a good pattern), ``unseen_share`` and ``unseen_direction_deg``.

   A pattern of lines shows a shift across them only (the aperture problem). ``unseen_share`` is the part of the picture
   where the shift along the pattern cannot be seen (0 when it is 5 % or less) and ``unseen_direction_deg`` the direction
   of the lines there, 0 to 180 counterclockwise from the +column axis (None when there are none or they run in several
   directions). There ``shift_rc_px`` and ``deflection_rad`` hold only the part across the lines, and the density is
   worked out from that part and from still air all round the edge, with a warning. Of 200 compact dips in front of stripes of
   any direction ``"lk"`` read 194 within 25 % without noise and 196 with noise of 2 % of the contrast, but only 54 with
   10 %; ``"hs"`` reads them about 15 % too small, and ``"piv"`` is not for stripes. Crossed lines, or lines
   with a faint texture, are left to ``"lk"``: with ``"hs"`` and ``"piv"`` 6 of 240 dips were off by more than 25 % with no
   warning. A background of dots needs none of this.
The integration assumes the
   field reaches the surrounding air at the edge; a flow that leaves the field makes the edge values wrong.
   Warns when a patch of the reference has no pattern (the shift there is taken as 0) and when ``shift_response`` is below 0.88 or
   above 1.2: a pattern of 1 to 2 px reads a third too small with ``"lk"``; when one direction of the pattern is read
   back worse than 0.75 or 1.35 of itself; and when ``unseen_share`` is not 0.
   Raises ValueError for images of different shape, values that are not finite, lengths not above 0 or an unknown
   method.

   Example::

       import numpy as np
       import bos
       import pivops

       r, c = np.mgrid[0:96, 0:96] - 48.0
       T = 293.15 + 30.0 * np.exp(-(r ** 2 + c ** 2) / (2 * 14.0 ** 2))       # a warm spot, 30 K above the room
       rho = bos.bos_density_from_temperature(T)
       pattern = pivops.piv_synth_particles((96, 96), density=0.08, diameter_px=2.5, seed=0)[0]
       s = bos.bos_synth(pattern, rho, 7e-4, 0.05, 2.0, 7e-4)
       m = bos.bos_measure(pattern, s["image"], 7e-4, 0.05, 2.0, 7e-4)
       dip = rho.min() - rho[0].mean()
       assert abs(m["density_change_kg_m3"].min() / dip - 1.0) < 0.1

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

- [air_density_and_vessels](../../../../examples/air_density_and_vessels.py) — `py -3.11 examples/air_density_and_vessels.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](../imaging/wavefront_stats.md) · [sfr_from_edge](../imaging/sfr_from_edge.md) · [grow_surface](../grown_surface/grow_surface.md) · [surface_image](../grown_surface/surface_image.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md)

## 同カテゴリ(`schlieren`)

[bos_synth](bos_synth.md) · [bos_density_from_temperature](bos_density_from_temperature.md)

---
*Provenance: bos.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
