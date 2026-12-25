---
op: lens_design_start
dim: optics
category: lensstart
in: 
out: table
gpu: なし
examples: [lens_design_start]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.4  # fullseye lib version this note was generated for
---

# lens_design_start — OPTICS `lensstart` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.lens_design_start(sensor_mm: 'tuple[float, float] | None' = None, sensor_px: 'tuple[int, int] | None' = None, pixel_um: 'float | None' = None, sensor_format: 'str | None' = None, field_mm: 'float | tuple[float, float] | None' = None, magnification: 'float | None' = None, working_distance_mm: 'float | None' = None, focal_mm: 'float | None' = None, detail_mm: 'float | None' = None, pixels_per_detail: 'float | None' = None, wavelength_nm: 'float | tuple[float, float] | None' = None, f_number: 'float | None' = None, depth_mm: 'float | None' = None, max_length_mm: 'float | None' = None, mount: 'str | None' = None, telecentric: 'bool' = False, distance_from: 'str' = 'lens_front') -> 'dict'` (実装を直接呼ぶなら `import lensstart; lensstart.lens_design_start(sensor_mm: 'tuple[float, float] | None' = None, sensor_px: 'tuple[int, int] | None' = None, pixel_um: 'float | None' = None, sensor_format: 'str | None' = None, field_mm: 'float | tuple[float, float] | None' = None, magnification: 'float | None' = None, working_distance_mm: 'float | None' = None, focal_mm: 'float | None' = None, detail_mm: 'float | None' = None, pixels_per_detail: 'float | None' = None, wavelength_nm: 'float | tuple[float, float] | None' = None, f_number: 'float | None' = None, depth_mm: 'float | None' = None, max_length_mm: 'float | None' = None, mount: 'str | None' = None, telecentric: 'bool' = False, distance_from: 'str' = 'lens_front') -> 'dict'`、台帳から引くなら `opsoptics.get("lens_design_start")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

カメラのレンズを選ぶとき・光学設計を始めるときの入口: センサ・視野・作動距離・見たい細部から焦点距離と F 値を出し、設計が要るか市販で足りるかを返す(``table``)。

Start here when a camera and a part are given but no lens. The function checks the requirements, works out the
paraxial numbers and says whether an ordinary machine-vision lens is enough. It does not design a lens.

What to give (every length in the unit of its name):

- the sensor: *sensor_mm* (width, height), or *sensor_px* (columns, rows) with *pixel_um*, or *sensor_format*
  such as ``"2/3"`` (a class name, so only approximate; best together with *sensor_px*);
- two of these three: the field (*field_mm*, the width or (width, height) that must be visible at the object; or
  *magnification*, image / object), *working_distance_mm*, *focal_mm*. Without a field, *detail_mm* and the pixel
  size give the magnification;
- if known: *detail_mm* (smallest detail to be seen) and *pixels_per_detail* (default 2, the least that sampling
  allows), *wavelength_nm* (one value or (shortest, longest)), *f_number* or *depth_mm* (the depth that must be
  sharp at once), *max_length_mm* (object to sensor), *mount* (``"C" "CS" "S" "F" "M42" "M58" "M72"``),
  *telecentric* (``True`` when the size of the image must not depend on the distance).

*distance_from* says where the working distance starts: ``"lens_front"`` (what one measures) or
``"principal_plane"`` (what the thin-lens formula needs). Where the principal plane lies is known only for a
particular lens. For ``"lens_front"`` the numbers treat the two as equal, and ``paraxial["focal_range_mm"]`` shows
what follows if the plane lies up to 30 mm, or one focal length, behind the front.

Returns ``{"verdict", "design_needed", "summary", "reasons", "requirements", "paraxial", "stock", "assumptions",
"cannot_tell", "next_steps", "sources"}``. ``verdict`` is one of

- ``stock_lens`` - an ordinary lens does it at the asked distance;
- ``stock_lens_other_distance`` - an ordinary lens does it when the camera moves by the stated amount;
- ``special_stock_lens`` - a class made for the purpose (macro, telecentric, infrared, large sensor);
- ``custom_design_likely`` - outside the usual ranges, or two special needs at once;
- ``change_requirements`` - no lens can do it, designed or bought: the camera or a requirement has to change;
- ``cannot_tell`` - a deciding fact lies outside what this function knows.

``design_needed`` is ``True``, ``False`` or ``None`` (cannot tell). ``reasons`` starts with what decides; each entry has ``check``,
``status`` (``ok``, ``attention``, ``special``, ``outside``, ``impossible``, ``unknown``), ``value``, ``limit``,
``unit``, ``text`` and ``source``. ``stock["focal_lengths"]`` lists the usual focal lengths around the computed one
with the field at the asked distance and the distance for the asked field. ``next_steps`` names ops with arguments
that can be used as they are. Quantities that do not exist are ``None``, never infinite.

**Raises** ``ValueError``: missing essentials, two values that contradict each other (both are named), numbers that
are not positive and finite, and numbers outside the range of their unit.

Limits: thin lens, pupil magnification 1, no aberrations and no distortion. Whether a particular lens is sharp
enough, how close it focuses and how long it is are in its data sheet, not here.

Example::

    r = lens_design_start(sensor_format="2/3", sensor_px=(2448, 2048), field_mm=100.0,
                          working_distance_mm=300.0, detail_mm=0.1)
    r["verdict"], r["paraxial"]["focal_mm"], r["stock"]["recommended"]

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

- [lens_design_start](../../../../examples/lens_design_start.py) — `py -3.11 examples/lens_design_start.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](../imaging/wavefront_stats.md) · [sfr_from_edge](../imaging/sfr_from_edge.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md) · [tolerance_analysis](../design/tolerance_analysis.md) · [wavefront_from_opd](../design/wavefront_from_opd.md)

## 同カテゴリ(`lensstart`)

—

---
*Provenance: lensstart.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
