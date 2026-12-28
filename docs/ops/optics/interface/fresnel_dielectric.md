---
op: fresnel_dielectric
dim: optics
category: interface
in: signal
out: signal
gpu: あり(許可リスト)
examples: [example_polarization_metal, glass_and_mirror_optics, poc_phase_measuring_deflectometry, poc_polarization_specular, poc_pv_thermal_survey, poc_shape_from_polarization]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# fresnel_dielectric — OPTICS `interface` op

- **データ種**: `signal` → `signal`
- **呼び出し**: `import fullseye as fs; fs.ledger.fresnel_dielectric(cos_i, n1=1.0, n2=1.5, polarization='unpolarized') -> 'np.ndarray'` (実装を直接呼ぶなら `import glassmirror; glassmirror.fresnel_dielectric(cos_i, n1=1.0, n2=1.5, polarization='unpolarized') -> 'np.ndarray'`、台帳から引くなら `opsoptics.get("fresnel_dielectric")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(1,048,576 画素)以上で GPU を選ぶ

## 使い方

誘電体界面の Fresnel 反射率(配列対応、全反射を含む)。

cos_i: 入射角の cos(スカラまたは配列、0–1)。
n1/n2: 入射側 / 透過側の実屈折率。
polarization: "unpolarized"(既定、s と p の平均)/ "s" / "p"。

返り値: 反射率 R(cos_i と同形、0–1)。臨界角を超えた入射は **厳密に 1.0**(全反射)。

検算(テストで固定): 垂直入射で ((n1−n2)/(n1+n2))²(air→BK7 = 0.04)、
Brewster 角で p 偏光が 0(1e-15 未満)、臨界角超で 1.0。
透過率は 1 − R(吸収の無い界面なのでエネルギーが閉じる)。

空の入力(``cos_i`` が 0 要素)は ValueError。

$$R = \frac{1}{2} \left( \left( \frac{n_{1} c_{i} - n_{2} c_{t}}{n_{1} c_{i} + n_{2} c_{t}} \right)^{2} + \left( \frac{n_{1} c_{t} - n_{2} c_{i}}{n_{1} c_{t} + n_{2} c_{i}} \right)^{2} \right)$$

この式が成り立つのは次の時だけ: `polarization == 'unpolarized' and n1 * sqrt(1 - cos_i**2) <= n2`

R = `return` · n_1 = `n1` · n_2 = `n2` · c_i = `abs(cos_i)` · c_t = `sqrt(1 - (n1 / n2)**2 * (1 - cos_i**2))`


$$R = \left( \frac{n_{1} c_{i} - n_{2} c_{t}}{n_{1} c_{i} + n_{2} c_{t}} \right)^{2}$$

この式が成り立つのは次の時だけ: `polarization == 's' and n1 * sqrt(1 - cos_i**2) <= n2`

R = `return` · n_1 = `n1` · n_2 = `n2` · c_i = `abs(cos_i)` · c_t = `sqrt(1 - (n1 / n2)**2 * (1 - cos_i**2))`


$$R = \left( \frac{n_{1} c_{t} - n_{2} c_{i}}{n_{1} c_{t} + n_{2} c_{i}} \right)^{2}$$

この式が成り立つのは次の時だけ: `polarization == 'p' and n1 * sqrt(1 - cos_i**2) <= n2`

R = `return` · n_1 = `n1` · n_2 = `n2` · c_i = `abs(cos_i)` · c_t = `sqrt(1 - (n1 / n2)**2 * (1 - cos_i**2))`


$$R = 1$$

この式が成り立つのは次の時だけ: `n1 * sqrt(1 - cos_i**2) > n2`

R = `return`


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

- [example_polarization_metal](../../../../examples/example_polarization_metal.py) — `py -3.11 examples/example_polarization_metal.py`
- [glass_and_mirror_optics](../../../../examples/glass_and_mirror_optics.py) — `py -3.11 examples/glass_and_mirror_optics.py`
- [poc_phase_measuring_deflectometry](../../../../examples/poc_phase_measuring_deflectometry.py) — `py -3.11 examples/poc_phase_measuring_deflectometry.py`
- [poc_polarization_specular](../../../../examples/poc_polarization_specular.py) — `py -3.11 examples/poc_polarization_specular.py`
- [poc_pv_thermal_survey](../../../../examples/poc_pv_thermal_survey.py) — `py -3.11 examples/poc_pv_thermal_survey.py`
- [poc_shape_from_polarization](../../../../examples/poc_shape_from_polarization.py) — `py -3.11 examples/poc_shape_from_polarization.py`

## 型が繋がる次の op(`signal` を入力に取れる)

[emva_photon_transfer](../sensorchar/emva_photon_transfer.md) · [emva_quantum_efficiency](../sensorchar/emva_quantum_efficiency.md) · [emva_linearity_error](../sensorchar/emva_linearity_error.md) · [emva_snr_curve](../sensorchar/emva_snr_curve.md) · [emva_dark_current](../sensorchar/emva_dark_current.md) · [emva_total_snr](../sensorchar/emva_total_snr.md) · [emva_exposure_for_snr](../sensorchar/emva_exposure_for_snr.md) · [emva_photon_exposure](../sensorchar/emva_photon_exposure.md)

## 同カテゴリ(`interface`)

[fresnel_conductor](fresnel_conductor.md) · [brewster_angle_deg](brewster_angle_deg.md) · [critical_angle_deg](critical_angle_deg.md)

---
*Provenance: glassmirror.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
