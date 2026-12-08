---
op: render_transport
dim: optics
category: light_transport
in: table × images
out: images
gpu: あり(許可リスト)
examples: [poc_interreflection_fringe_error]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# render_transport — OPTICS `light_transport` op

- **データ種**: `table × images` → `images`
- **呼び出し**: `import fullseye as fs; fs.ledger.render_transport(transport, patterns, triangulation_deg=20.0, irradiance=1.0, black_level=0.0, rows=1)` (実装を直接呼ぶなら `import lighttransport; lighttransport.render_transport(transport, patterns, triangulation_deg=20.0, irradiance=1.0, black_level=0.0, rows=1)`、台帳から引くなら `opsoptics.get("render_transport")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(24 画素)以上で GPU を選ぶ

## 使い方

Render camera images of a concave Lambertian cross-section under projector patterns, through the light-transport matrix (direct + interreflection).

The orthographic projector is tilted *triangulation_deg* from the
vertical towards ``+x``; its frame (the pattern width ``W_p``) spans the
cross-section exactly, and each patch is lit by the average of the
projector pixels inside its footprint, times ``n·d`` and *irradiance*.
A deactivated projector pixel still emits *black_level* (Nayar's ``b``).
The radiosity ``B = T E`` is the camera image: one column per patch,
repeated over *rows* rows (the groove axis).

*transport* is a ``table`` from :func:`transport_matrix_radiosity` (pass
``n_bounces=0`` for the direct-only truth). *patterns* (``images``) must
be constant along each column (stripes or fringes parallel to the groove):
the 2-D transport is exact only then.

Returns a list of ``(rows, P)`` images (``images``).

**Raises** ``ValueError``: not a transport table; patterns empty, non-finite,
outside ``[0, 1]`` or varying along the groove axis (a checkerboard);
*triangulation_deg* outside ``(0, 80]`` or a patch facing away from the
projector (it would be in shadow); *irradiance* ``<= 0``; *black_level*
outside ``[0, 1)``; *rows* not an integer in ``[1, 4096]``.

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

- [poc_interreflection_fringe_error](../../../../examples/poc_interreflection_fringe_error.py) — `py -3.11 examples/poc_interreflection_fringe_error.py`

## 型が繋がる次の op(`images` を入力に取れる)

[film_thickness_map](../film/film_thickness_map.md) · [equirect_stabilize](../omni360/equirect_stabilize.md) · [equirect_from_fisheye_pair](../omni360/equirect_from_fisheye_pair.md) · [equirect_from_perspectives](../omni360/equirect_from_perspectives.md) · [grating_three_image_retrieve](../grating_interf/grating_three_image_retrieve.md) · [grating_step_period_estimate](../grating_interf/grating_step_period_estimate.md) · [retardation_unwrap_multiwavelength](../photoelastic/retardation_unwrap_multiwavelength.md) · [separate_direct_global](separate_direct_global.md)

## 同カテゴリ(`light_transport`)

[groove_profile](groove_profile.md) · [form_factors_2d](form_factors_2d.md) · [transport_matrix_radiosity](transport_matrix_radiosity.md) · [high_frequency_patterns](high_frequency_patterns.md) · [separate_direct_global](separate_direct_global.md) · [fringe_multipath_phase_error](fringe_multipath_phase_error.md) · [predict_fringe_phase_error](predict_fringe_phase_error.md) · [micro_phase_decode](micro_phase_decode.md)

---
*Provenance: lighttransport.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
