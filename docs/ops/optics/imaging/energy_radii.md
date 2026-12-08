---
op: energy_radii
dim: optics
category: imaging
in: image2d
out: table
gpu: なし
examples: [optical_design_metrics]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# energy_radii — OPTICS `imaging` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.energy_radii(psf, pixel_pitch_um=1.0, fractions=(0.5, 0.8, 0.9), kind='circle', centre='centroid')` (実装を直接呼ぶなら `import optics; optics.energy_radii(psf, pixel_pitch_um=1.0, fractions=(0.5, 0.8, 0.9), kind='circle', centre='centroid')`、台帳から引くなら `opsoptics.get("energy_radii")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The radius that holds a given fraction of a point-spread function's energy (``table``).

Solves the encircled (``kind='circle'``) or ensquared (``kind='square'``) energy curve for each
fraction in *fractions* (strictly between 0 and 1, at most 16, ascending or not) by bisection on the
exact edge-weighted curve of :func:`encircled_energy` / :func:`ensquared_energy`: the usual "radius
at 50 / 80 / 90 %" figures of merit, in micrometres.

Returns ``{"kind", "fractions", "radius_um", "diameter_um", "centre_px"}``: for a circle the
radius, for a square the half-width (``diameter_um`` is twice that, the pixel side); ``centre_px``
is ``(row, col)``. A fraction that the array never reaches (the window cuts the wings off) raises
rather than returning the array edge.

Ground truth: the Airy pattern's radii at 50 / 80 / 90 % are the roots of
``1 - J0(v)^2 - J1(v)^2 = fraction`` with ``v = 2 pi r / (lambda N)`` (tested against an independent root find).

**Raises** ``ValueError``: bad *psf* / *pixel_pitch_um* / *centre* (see :func:`encircled_energy`);
*kind* not ``'circle'`` or ``'square'``; a fraction outside (0, 1) or non-finite; a fraction the
array's energy does not reach inside the largest circle / square that fits.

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

## 背景知識ガイド(この op の手前にある物理・規約)

- [measurement_uncertainty](../../math/guides/measurement_uncertainty.md) — 計測の不確かさと校正の知識 — 「測れている」を主張するために
- [mv_cameras](../guides/mv_cameras.md) — 産業用カメラメーカー（センサとの紐付け・ラインスキャン / TDI）
- [virtual_machine_vision](../guides/virtual_machine_vision.md) — 仮想マシンビジョン — パラメータの洗い出しとオブジェクト模型

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [optical_design_metrics](../../../../examples/optical_design_metrics.py) — `py -3.11 examples/optical_design_metrics.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](wavefront_stats.md) · [sfr_from_edge](sfr_from_edge.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md) · [tolerance_analysis](../design/tolerance_analysis.md) · [wavefront_from_opd](../design/wavefront_from_opd.md)

## 同カテゴリ(`imaging`)

[psf_to_mtf](psf_to_mtf.md) · [mtf_diffraction](mtf_diffraction.md) · [encircled_energy](encircled_energy.md) · [ensquared_energy](ensquared_energy.md) · [mtf_tangential_sagittal](mtf_tangential_sagittal.md) · [wavefront_stats](wavefront_stats.md) · [edge_spread](edge_spread.md) · [sfr_from_edge](sfr_from_edge.md)

---
*Provenance: optics.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
