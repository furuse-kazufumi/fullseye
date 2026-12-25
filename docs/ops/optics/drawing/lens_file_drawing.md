---
op: lens_file_drawing
dim: optics
category: drawing
in: 
out: table
gpu: なし
examples: [optical_design_metrics]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.3  # fullseye lib version this note was generated for
---

# lens_file_drawing — OPTICS `drawing` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.lens_file_drawing(source=None, kind: 'str' = 'section', fields=None, wavelength_index=None, configuration=None, element: 'int' = 0, rays: 'int' = 3, view: 'str' = 'yz', scale=None, title=None, allow_partial: 'bool' = False, glass_dir=None, format: 'str' = 'drawing', path=None, dpi: 'float' = 150.0) -> 'dict'` (実装を直接呼ぶなら `import lensfiledraw; lensfiledraw.lens_file_drawing(source=None, kind: 'str' = 'section', fields=None, wavelength_index=None, configuration=None, element: 'int' = 0, rays: 'int' = 3, view: 'str' = 'yz', scale=None, title=None, allow_partial: 'bool' = False, glass_dir=None, format: 'str' = 'drawing', path=None, dpi: 'float' = 150.0) -> 'dict'`、台帳から引くなら `opsoptics.get("lens_file_drawing")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

``.zmx`` のレンズのファイルから図を 1 回で作る(``table``)—— 断面図と光線図、または単レンズの製作図。

*source* is what ``lensfile.lens_file_read`` takes: a ``.zmx`` path, the file's text or bytes (UTF-16 with or
without a byte-order mark, UTF-8, Latin-1), or ``None`` for the bundled example. *kind* is ``"section"``
(the meridional section with real rays, one colour per field; a file with coordinate breaks, mirrors, tilts or
decentres is drawn as a folded system in the plane *view*, ``"yz"`` or ``"zx"``) or ``"element"`` (the
manufacturing drawing of glass element *element* of a coaxial file, front to back from 0). *fields* is
``None`` (every field of the file, at most 6) or a list of 0-based field indices; *wavelength_index* picks a
wavelength of the file (default: the primary); *configuration* picks a configuration of a multi-configuration
file (0-based, default: the active one). *rays*, *scale* and *title* go to the drawing op (default title: the
file's ``NAME`` when it is printable ASCII). *allow_partial* and *glass_dir* go to the reader.

*format* ``"svg"`` or ``"dxf"`` adds the written text as ``text``; *path* writes the file by its extension
(``.svg``, ``.dxf``, ``.png`` at *dpi*; PNG needs matplotlib).

Returns ``{"kind": "lens_file_drawing", "drawing", "drawing_op", "system", "source", "encoding", "name", "noncoaxial",
"fields", "wavelength_um", "configuration", "n_configurations", "approximate", "notes", "report"}`` plus
``text`` / ``path`` when asked. ``fields`` lists the drawn fields as the file gives them (``x``, ``y``, the
value the drawing used); ``notes`` holds every reader note and everything the drawing did not apply, the same
lines that are written under the drawing; ``report`` is the reader's keyword inventory (read / ignored /
unsupported); ``system`` is the system the drawing was made from (the configuration asked for; a folded one when
the file has coordinate breaks or mirrors), for ``lens_outline``, ``optics_export`` and the other system ops.

Example::

    r = lens_file_drawing("triplet.zmx", path="triplet.svg")
    r["notes"]                                     # [] when nothing was approximated or left out
    lens_file_drawing("folded.zmx", format="dxf")["text"]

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

- [optical_design_metrics](../../../../examples/optical_design_metrics.py) — `py -3.11 examples/optical_design_metrics.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](../imaging/wavefront_stats.md) · [sfr_from_edge](../imaging/sfr_from_edge.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md) · [tolerance_analysis](../design/tolerance_analysis.md) · [wavefront_from_opd](../design/wavefront_from_opd.md)

## 同カテゴリ(`drawing`)

[lens_section_drawing](lens_section_drawing.md) · [vision_setup_drawing](vision_setup_drawing.md) · [lens_element_drawing](lens_element_drawing.md) · [drawing_svg](drawing_svg.md) · [drawing_dxf](drawing_dxf.md) · [drawing_raster](drawing_raster.md) · [svg_entities](svg_entities.md) · [dxf_entities](dxf_entities.md)

---
*Provenance: lensfiledraw.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
