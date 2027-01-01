---
op: bent_sheet
dim: solidconv
category: section
in: table
out: table
gpu: なし
examples: [section_dimensions]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# bent_sheet — SOLIDCONV `section` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.bent_sheet(rings, *, thickness_tol: 'float' = 0.05, k_factor: 'float | None' = None, straight_tol_deg: 'float' = 0.05, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'` (実装を直接呼ぶなら `import sectiondims; sectiondims.bent_sheet(rings, *, thickness_tol: 'float' = 0.05, k_factor: 'float | None' = None, straight_tol_deg: 'float' = 0.05, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'`、台帳から引くなら `opssolidconv.get("bent_sheet")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

丸い曲げの展開長を測る。鋭角の板は図面・CAD で展開する。 / Unfold round bends. Use drawings or CAD for sharp corners.

Supply one closed section ring in mm or a closed ``mesh_cut_by_plane`` result.
Samples may miss the corners. The model fits both square ends, each flat, and
paired tangent arcs of a common thickness. ``thickness_tol`` is fractional and
``straight_tol_deg`` checks paired directions. Each bend gives its angle and
inner and outer radii. ``radius_source`` identifies a radius that needs the
assumption of tangency to both flats. With ``k_factor`` in [0, 1], developed
length includes the allowance at ``inner_radius_mm + k_factor*thickness_mm``.
Sharp-cornered plates have no measured tangent arc for that allowance.
Measure their straight legs directly and use the drawing or CAD flat pattern.
If the bend measurements support thickness variation, use the measured
thickness there and a forming model.

``noise_mm`` is the per-coordinate point standard deviation. Omit it to estimate
noise or set it to zero when there is no point noise. Decimal file grids
contribute a separate coordinate allowance, reported as ``rounding_mm``.
Set ``chord_error_mm`` to the maximum boundary sag for a coarse mesh.
``uncertainty`` gives absolute half-widths. Separate bends in the same
direction need a sampled flat between them. A square end can be resolved
from face samples or two sharp corners with independently sampled adjoining
flats. Corner-only ends have a wider uncertainty. Sample each end face
between its corners if the developed length needs a narrow interval.
Rounded or ambiguous
closures give ``None`` for their leg lengths and developed length. Supply the
untrimmed outline or leave crop closures open. A square crop with the same
samples as a cut end is geometrically indistinguishable from it.
Thickness remains available for a resolved outline. Invalid or ambiguous
geometry, including an unresolved sharp bend or a 180-degree return, raises
``ValueError``. Sample opposing leg faces over a shared span and the curved
face away from both flats.
With point noise of 0.01 mm or more the developed length is declined more often.
Large searches can refuse within the 5 s work limit.

一定厚の曲げ板を二つの直角な端面、両側の直線、接線連続の円弧で当てはめる。角の点は不要。
曲げ角、内外の半径、板厚、仮想交点と接点までの脚長にそれぞれ誤差幅を返す。
鋭い角は接線連続の円弧を持たないため、展開長を返さない。脚を直接測り、図面または CAD の展開形状を使う。
曲げ部の厚さの変化が観測できる場合は、その実測値と成形モデルを使う。
``radius_source`` は半径を決めるために二つの直線との接線条件が必要な場合に明示する。
``k_factor`` を指定すると展開長も求める。雑音がゼロでも、ファイルの十進格子による丸めを ``rounding_mm`` で返す。
同方向の二つの曲げの間には観測した直線部が必要。端面は面上の実測点、または両側の直線と二つの鋭い角から求める。
角だけから求めた端面は誤差幅を広げる。展開長の誤差幅を狭めるには端面の角の間も測る。
丸みや不確かな閉鎖があれば、その脚長と展開長は ``None`` とする。
同じ形の直角な切り抜きと端面は区別できないため、切り抜きのない輪郭を使うか切り抜き部を閉じない。
向かい合う平面の観測区間が重ならない場合や、鋭い角と円弧を区別できない場合は ``ValueError``。
点雑音が 0.01 mm 以上では、展開長を断る割合が増える。
雑音は ``noise_mm``、弦の最大矢高は ``chord_error_mm``。探索時間は最大 5 秒。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [section_dimensions](../../../../examples/section_dimensions.py) — `py -3.11 examples/section_dimensions.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mesh_extrude_polygon](../solid/mesh_extrude_polygon.md) · [mesh_revolve_polygon](../solid/mesh_revolve_polygon.md) · [mesh_from_shape](../solid/mesh_from_shape.md) · [mesh_cut_by_plane](mesh_cut_by_plane.md) · [mesh_shadow_region](mesh_shadow_region.md) · [section_wall_thickness](section_wall_thickness.md) · [section_holes](section_holes.md)

## 同カテゴリ(`section`)

[mesh_cut_by_plane](mesh_cut_by_plane.md) · [mesh_shadow_region](mesh_shadow_region.md) · [section_wall_thickness](section_wall_thickness.md) · [section_holes](section_holes.md)

---
*Provenance: sectiondims.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
