---
op: grow_surface
dim: optics
category: grown_surface
in: any
out: table
gpu: なし
examples: [surface_with_defects]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# grow_surface — OPTICS `grown_surface` op

- **データ種**: `any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.grow_surface(recipe, shape=(512, 512), um_per_px=2.0, seed=0, overrides=None, tileable=False)` (実装を直接呼ぶなら `import surfacegrow; surfacegrow.grow_surface(recipe, shape=(512, 512), um_per_px=2.0, seed=0, overrides=None, tileable=False)`、台帳から引くなら `opsoptics.get("grow_surface")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Grow an industrial surface and its defects, with their truth, from a recipe of how it is made -> dict.

``recipe``: a recipe name (:func:`surface_recipes`), a part name, a step ``{"part": name, param: value, ...}``
or a list of these (applied in order; recipes and defects mix freely, e.g. ``["turning", {"part": "scratch"}]``).
``shape``: (rows, cols). ``um_per_px``: the pixel size in µm. ``seed``: an integer; the same seed gives the same
surface. ``overrides``: ``{"part.param": value}`` or ``{"param": value}`` (see the module). ``tileable``: wrap
at the edges.

Returns ``height_um`` (H, W), ``reflectance`` (H, W, 3, normal-incidence, linear), ``roughness`` (H, W,
microfacet roughness in (0, 1]), ``metal`` (H, W, bool), ``defects`` (list of dicts: ``kind``, ``mask``,
``length_um``, ``width_um``, ``depth_um``, see below), ``masks`` (named patches from ``spread``), ``checks``
(formula against measurement, per part that has one), ``recipe`` (the steps as run, JSON), ``um_per_px``,
``seed`` and ``tileable``.

The truth of a defect: for ``scratch`` and ``crack`` the whole length drawn (branches included), and
``length_in_image_um``, the part of it that is on the surface; the width is the full width of the groove at its
foot (at half depth it is about half of that, and never drawn narrower than one pixel). For ``dent`` the diameter
of the rim, also when it reaches over the edge. For ``rust`` and ``peel`` the size of the largest piece along its
own axes, with ``pieces``; the depth of ``rust`` is the deepest pit. For ``scratch``, ``crack`` and ``dent``
``depth_um`` is the depth asked.
A standalone ``peel`` creates a coating with a bare patch. With a prior film, it reports the thickness removed
and refuses a patch with no coating left. ``peel`` 単独では剥離部のある塗膜を作る。先に塗膜があれば除去した厚さを返し、
パッチに塗膜が残っていなければエラーになる。

Every defect reports ``mask``, ``area_in_image_um2`` and ``depth_in_image_um`` on the finished surface, against
the same surface grown without the defect. ``scratch`` and ``crack`` also report ``length_in_image_um``. The
size of rust and peel also reflects the finished surface. 仕上げ後のマスク・面積・深さは全欠陥に付き、
``length_in_image_um`` は傷と割れに付く。
A pixel is in the mask while it shows 5 % of the defect's depth, or its look
(for ``peel``: where at least half of the coating is gone, and that still shows).
``depth_in_image_um`` is the largest drop of a pixel in the mask: less than asked where the bottom of a narrow
groove falls between pixels or a coating fills it, more for a dent that flattens a rough surface. ``remains`` is
False when nothing is left (peeled off with the coating, covered, blasted away): the mask is empty, the values in
the image are 0. A defect with no pixel on the surface is refused.

A kind of your own is a list of steps; save it as JSON and pass it back as the recipe::

    mine = [{"part": "material", "name": "brass"},
            {"part": "grooves", "count_per_mm2": 200, "length_um": 900, "angle_deg": 45, "spread_deg": 2},
            {"part": "impacts", "coverage": 0.1, "ball_radius_um": 60, "depth_um": 1}]
    text = json.dumps(mine)
    s = grow_surface(json.loads(text), (512, 512), 2.0, seed=1)
    s = grow_surface(json.loads(text) + ["scratch"], (512, 512), 2.0, seed=1, overrides={"scratch.depth_um": 3})

``surface_parts()`` gives every part with its parameters and their defaults.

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

- [surface_with_defects](../../../../examples/surface_with_defects.py) — `py -3.11 examples/surface_with_defects.py`

## 型が繋がる次の op(`table` を入力に取れる)

[abcd_matrix](../geometric/abcd_matrix.md) · [wavefront_stats](../imaging/wavefront_stats.md) · [sfr_from_edge](../imaging/sfr_from_edge.md) · [surface_image](surface_image.md) · [paraxial_trace](../design/paraxial_trace.md) · [seidel_coefficients](../design/seidel_coefficients.md) · [spot_stats](../design/spot_stats.md) · [tolerance_analysis](../design/tolerance_analysis.md)

## 同カテゴリ(`grown_surface`)

[surface_image](surface_image.md) · [surface_parts](surface_parts.md) · [surface_recipes](surface_recipes.md)

---
*Provenance: surfacegrow.py — OPTICS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
