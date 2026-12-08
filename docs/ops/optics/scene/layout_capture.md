---
op: layout_capture
dim: optics
category: scene
in: table
out: table
gpu: なし
examples: [poc_nir_silicon_transmission, poc_optics_drawings, vision_layout_from_catalog]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# layout_capture — OPTICS `scene` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.layout_capture(layout: 'dict', exposure_ms: 'float' = 10.0, supersample: 'int' = 2, spectral_samples: 'int' = 1, apply_diffraction: 'bool' = True, apply_defocus: 'bool' = False, raw: 'bool' = False, mode: 'str' = 'rgb') -> 'dict'` (実装を直接呼ぶなら `import optscene; optscene.layout_capture(layout: 'dict', exposure_ms: 'float' = 10.0, supersample: 'int' = 2, spectral_samples: 'int' = 1, apply_diffraction: 'bool' = True, apply_defocus: 'bool' = False, raw: 'bool' = False, mode: 'str' = 'rgb') -> 'dict'`、台帳から引くなら `opsoptics.get("layout_capture")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

レイアウトのとおりに撮る(スペクトル -> 回折 -> 被写界深度 -> センサー)。

``spectral_samples`` > 1 で光源のスペクトルを重ね合わせる(ハロゲンのような
広帯域はこれが要る。LED は 1-3 本、レーザーは 1 本で足りる)。
``raw=True`` なら量子化前の放射輝度も返す。

``mode`` は 2 つ(既定は従来どおり "rgb"):
  * ``"rgb"`` —— 材質は可視の RGB(金属の色・RGB の albedo)、透過率と QE は**波長によらない**スカラ。
  * ``"spectral"`` —— 像 = Σ_λ w(λ) · 放射輝度(λ) · T_lens(λ) · QE(λ) · λ/550 nm。w は
    ``light_wavelengths`` のエネルギーの重み、λ/550 nm はエネルギー → 光子数の比(λ/hc)、QE(λ) は
    ``sensor_spec`` の ``qe_curve`` か Si の模型(Green 2008 の n,k、``qe_reference_nm`` で
    ``quantum_efficiency`` に合わせる)、放射輝度(λ) は材質をその波長に落として撮る(金属は材料表の n,k、
    誘電体は n(λ) と任意で k の吸収、lambert は ``reflectance_curve``)。3 チャネルは同じ値(単色センサ)。
    550 nm の単色・平らな QE・平らな透過率・灰色の lambert なら "rgb" と同じ数になる。

回折ぼけは**波長ごと**に掛けてから足す(エアリー半径は λ に比例する)。2026-10-15 まではバジェットの
1 波長だけで掛けていた。同軸照明があれば、像にハーフミラーの透過率を掛ける。

返り値 dict: ``image``(量子化済み)/ ``radiance``(raw のとき)/ ``depth_mm`` /
``part_mask`` / ``defect_mask`` / ``budget`` / ``mode`` / ``spectral_terms``(波長・重み・
T·QE·光子比の一覧)/ ``assumptions``(分光の経路で置いた仮定)。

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

- [dataset_conventions](../../annotate/guides/dataset_conventions.md) — 学習データセット規約の知識 — COCO / YOLO / VOC と外観検査での落とし穴
- [mv_cameras](../guides/mv_cameras.md) — 産業用カメラメーカー（センサとの紐付け・ラインスキャン / TDI）
- [mv_illumination_practice](../guides/mv_illumination_practice.md) — 照明の実務知識 — 波長・偏光・点灯方式・外光・安全
- [mv_image_sensors](../guides/mv_image_sensors.md) — 産業用イメージセンサ（現行品中心）
- [virtual_machine_vision](../guides/virtual_machine_vision.md) — 仮想マシンビジョン — パラメータの洗い出しとオブジェクト模型

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_nir_silicon_transmission](../../../../examples/poc_nir_silicon_transmission.py) — `py -3.11 examples/poc_nir_silicon_transmission.py`
- [poc_optics_drawings](../../../../examples/poc_optics_drawings.py) — `py -3.11 examples/poc_optics_drawings.py`
- [vision_layout_from_catalog](../../../../examples/vision_layout_from_catalog.py) — `py -3.11 examples/vision_layout_from_catalog.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](../imaging/wavefront_stats.md) · [sfr_from_edge](../imaging/sfr_from_edge.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md) · [tolerance_analysis](../design/tolerance_analysis.md) · [wavefront_from_opd](../design/wavefront_from_opd.md)

## 同カテゴリ(`scene`)

[scene_material](scene_material.md) · [scene_plane](scene_plane.md) · [scene_sphere](scene_sphere.md) · [scene_box](scene_box.md) · [scene_cylinder](scene_cylinder.md) · [surface_defect](surface_defect.md) · [surface_finish](surface_finish.md) · [random_defects](random_defects.md)

---
*Provenance: optscene.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
