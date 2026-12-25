---
op: noncoaxial_system
dim: optics
category: noncoaxial
in: 
out: table
gpu: なし
examples: [poc_lens_file_roundtrip, poc_noncoaxial_optics, poc_photograph_through_prescription]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.3  # fullseye lib version this note was generated for
---

# noncoaxial_system — OPTICS `noncoaxial` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.noncoaxial_system(elements=None, stop: 'str | int | None' = None, object_mm=inf, wavelength_um=0.58756, index_object: 'float | tuple[float, float] | str' = 1.0, field=(0.0, 0.0), image_mm=None, image_tilt=(0.0, 0.0), object_tilt=(0.0, 0.0))` (実装を直接呼ぶなら `import raytrace3d; raytrace3d.noncoaxial_system(elements=None, stop: 'str | int | None' = None, object_mm=inf, wavelength_um=0.58756, index_object: 'float | tuple[float, float] | str' = 1.0, field=(0.0, 0.0), image_mm=None, image_tilt=(0.0, 0.0), object_tilt=(0.0, 0.0))`、台帳から引くなら `opsoptics.get("noncoaxial_system")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Build a validated non-coaxial sequential system (``table``) — surfaces, coordinate breaks, folds, plates.

*elements* is a list of dicts (``"type"`` defaults to ``"surface"``), or the dict returned by
``raytrace.lens_system`` (see below):

* ``{"type": "surface", "R", "t", "n", "k", "ap", "mirror", "asph", "decenter", "tilt", "coating",
  "beamsplitter": {"R": r, "branch": "transmit"|"reflect"}}`` — as in ``raytrace.lens_system``;
  ``decenter`` / ``tilt`` act on that surface only. ``coating`` is used by the ghost analysis
  (None / ``"bare"``, a material name = a quarter-wave single layer, ``[(material, nm), ...]`` from the
  incident side, or ``{"R": r}``).
* ``{"type": "break", "decenter": (dx, dy), "tilt": (ax, ay, az), "order": "xyz"|"zyx", "t"}`` — a
  coordinate break (decenter, then rotate about x, the new y, the new z; degrees) that moves every later
  surface; ``{"type": "break", "undo": j}`` is the exact inverse of break record *j*.
* ``{"type": "return", "to": j, "t"}`` — go back to the coordinate system at the entry of record *j*.
* ``{"type": "fold_mirror", "tilt": (ax, ay), "t", "ap", "R", "reflectance"}`` — a mirror tilted by
  (ax, ay); the axis is reflected (45° folds by 90°) and ``t`` runs along the folded axis.
* ``{"type": "plate", "thickness", "n", "tilt": (ax, ay), "wedge": (wx, wy), "t", "beamsplitter": r,
  "branch", "coating_front", "coating_back"}`` — a tilted plane-parallel (or wedged) plate, or a plate
  beamsplitter; ``t`` is measured from the front vertex along the incoming axis (transmit branch) or
  along the reflected axis (reflect branch).

*stop* is the **record** index of the aperture stop (default: the first surface); *field* is
``(fx, fy)`` (degrees for an object at infinity, mm otherwise); *image_tilt* / *object_tilt* tilt the
image / object plane about the local x and y axes (degrees; Scheimpflug). The last record's ``t`` is the
distance to the image plane (``None`` = the paraxial focus along the axis ray).

A ``lens_system`` dict brings its surfaces (ideal lenses included), media, object distance, wavelength,
field, image plane and ``aim``. For a field ``(0, fy)`` its vignetting factors act too and the traces equal
``raytrace``'s to 1e-12; only with ``aim="stop"`` and a distant finite object do they keep rays at the rim of
the stop that ``raytrace`` loses to rounding or refuses. A field with an x component is aimed at the stop with
real rays, without the vignetting factors. ``object_mm``, ``wavelength_um`` and ``index_object`` replace the
values of the prescription; an argument with its default value counts as not given.

Default: a singlet f ≈ 100 mm followed by a 45° fold mirror (the image lands along +y).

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

- [poc_lens_file_roundtrip](../../../../examples/poc_lens_file_roundtrip.py) — `py -3.11 examples/poc_lens_file_roundtrip.py`
- [poc_noncoaxial_optics](../../../../examples/poc_noncoaxial_optics.py) — `py -3.11 examples/poc_noncoaxial_optics.py`
- [poc_photograph_through_prescription](../../../../examples/poc_photograph_through_prescription.py) — `py -3.11 examples/poc_photograph_through_prescription.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](../imaging/wavefront_stats.md) · [sfr_from_edge](../imaging/sfr_from_edge.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md) · [tolerance_analysis](../design/tolerance_analysis.md) · [wavefront_from_opd](../design/wavefront_from_opd.md)

## 同カテゴリ(`noncoaxial`)

[noncoaxial_example](noncoaxial_example.md) · [noncoaxial_layout](noncoaxial_layout.md) · [noncoaxial_trace](noncoaxial_trace.md) · [noncoaxial_spot](noncoaxial_spot.md) · [image_orientation](image_orientation.md) · [beamsplitter_branches](beamsplitter_branches.md) · [tilted_plate_shift](tilted_plate_shift.md) · [scheimpflug_tilt](scheimpflug_tilt.md)

---
*Provenance: raytrace3d.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
