---
op: drop_profile
dim: optics
category: liquid_shape
in: scalar × scalar
out: table
gpu: なし
examples: [drop_contact_angle]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# drop_profile — OPTICS `liquid_shape` op

- **データ種**: `scalar × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.drop_profile(volume_ul, contact_angle_deg, surface_tension_mn_m=72.8, delta_rho_kg_m3=997.0, g_m_s2=9.80665, n_steps=2000)` (実装を直接呼ぶなら `import dropshape; dropshape.drop_profile(volume_ul, contact_angle_deg, surface_tension_mn_m=72.8, delta_rho_kg_m3=997.0, g_m_s2=9.80665, n_steps=2000)`、台帳から引くなら `opsoptics.get("drop_profile")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

体積と接触角を決めた、台の上の滴の輪郭(重力つきの Young–Laplace の式)。

Outline of a sessile drop of a given volume and contact angle -> dict.

The apex radius ``b`` is found by bisection so that the outline holds ``volume_ul`` (1 uL = 1 mm^3), then the outline
is integrated from the apex to the contact angle with about ``n_steps`` Runge-Kutta steps (4th order; the last step
ends exactly at the angle). Defaults are water on a surface in air at 20 degC (72.8 mN/m, 997 kg/m^3 less the air).

Returns ``x_mm`` (distance from the axis), ``z_mm`` (height above the surface, 0 at the contact line), ``phi_deg``
(tangent angle along the outline), ``apex_radius_mm``, ``capillary_length_mm``, ``bond_number`` ((b / l_c)^2),
``height_mm``, ``base_radius_mm``, ``volume_ul`` (of the computed outline), ``contact_angle_deg``.

Raises ValueError for a volume, a surface tension, a density difference or a gravity that is not positive and finite,
a contact angle outside (0, 180) degrees, or fewer than 50 steps.

Example::

    import dropshape

    r = dropshape.drop_profile(5.0, 90.0)                    # 5 uL of water at 90 degrees
    print(round(r["height_mm"], 3), round(r["base_radius_mm"], 3))
    assert abs(r["volume_ul"] - 5.0) < 1e-9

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

[drop_shape_fit](drop_shape_fit.md) · [drop_contact_angles](drop_contact_angles.md) · [drop_baseline_detect](drop_baseline_detect.md)

---
*Provenance: dropshape.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
