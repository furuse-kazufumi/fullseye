---
op: register_light
dim: optics
category: scene
in: 
out: text
gpu: なし
examples: [vision_layout_from_catalog]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# register_light — OPTICS `scene` op

- **データ種**: `なし` → `text`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.register_light(maker: 'str', model: 'str', kind: 'str' = 'ring', radius_mm: 'float' = 60.0, height_mm: 'float' = 100.0, size_mm: 'float' = 25.0, source: 'str' = 'led', wavelength_nm: 'float' = 630.0, bandwidth_nm: 'float' = 25.0, oem_of: 'str' = None) -> 'str'` (実装を直接呼ぶなら `import optscene; optscene.register_light(maker: 'str', model: 'str', kind: 'str' = 'ring', radius_mm: 'float' = 60.0, height_mm: 'float' = 100.0, size_mm: 'float' = 25.0, source: 'str' = 'led', wavelength_nm: 'float' = 630.0, bandwidth_nm: 'float' = 25.0, oem_of: 'str' = None) -> 'str'`、台帳から引くなら `opsoptics.get("register_light")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

手元の照明をカタログに登録する(データシートの値をそのまま入れる)。

``oem_of`` に元の「メーカー 型番」を書いておくと、OEM で名前が違うだけの同一品を
後から突き合わせられる。返り値は登録した鍵(「メーカー 型番」)。

登録先はプロセス内のカタログ(``light_catalog`` が返す表)で、**ファイルには
保存されない** ―― 次の起動では消える。同じ鍵を二度登録すると黙って上書きする。

- ``maker``, ``model``: どちらも空でない文字列。空なら ``ValueError``(型番だけ
  では OEM 品を特定できないため両方必須)。
- ``kind``: ring / dome / bar / coaxial / backlight(器具の形)。
- ``radius_mm``, ``height_mm``, ``size_mm``: 正の有限値 [mm]。``radius_mm`` は
  発光面の半径、``height_mm`` はワークからの高さ、``size_mm`` は器具の実体の
  差し渡し(鏡面に映る大きさ)。
- ``source``: led / halogen / laser。``wavelength_nm`` は正、``bandwidth_nm`` は
  ここでは float 化するだけ(負を入れると ``light_spec`` で拒否される)。
- ``oem_of``: 元品の鍵、または ``None``。存在確認はしない。
- 返り値: ``"<maker> <model>"`` の鍵。``light_spec(model=鍵)`` で諸元を引ける。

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

- [vision_layout_from_catalog](../../../../examples/vision_layout_from_catalog.py) — `py -3.11 examples/vision_layout_from_catalog.py`

## 型が繋がる次の op(`text` を入力に取れる)

[grow_surface](../grown_surface/grow_surface.md) · [tolerance_table_from_zmx](../tolerancing/tolerance_table_from_zmx.md) · [svg_entities](../drawing/svg_entities.md) · [dxf_entities](../drawing/dxf_entities.md)

## 同カテゴリ(`scene`)

[scene_material](scene_material.md) · [scene_plane](scene_plane.md) · [scene_sphere](scene_sphere.md) · [scene_box](scene_box.md) · [scene_cylinder](scene_cylinder.md) · [surface_defect](surface_defect.md) · [surface_finish](surface_finish.md) · [random_defects](random_defects.md)

---
*Provenance: optscene.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
