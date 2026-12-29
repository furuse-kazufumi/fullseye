---
op: section_holes
dim: solidconv
category: section
in: table
out: table
gpu: なし
examples: [poc_real_stereo_depth, section_dimensions]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# section_holes — SOLIDCONV `section` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.section_holes(rings, *, round_tol: 'float' = 0.02, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'` (実装を直接呼ぶなら `import sectiondims; sectiondims.section_holes(rings, *, round_tol: 'float' = 0.02, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'`、台帳から引くなら `opssolidconv.get("section_holes")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

丸穴と長穴の寸法を測る / Measure round bores and rounded-end slots in mm.

Supply closed rings in mm or a closed ``mesh_cut_by_plane`` result. Odd-depth
rings are candidates. ``holes`` has fitted centres and diameters even when
``roundness_resolved`` is false. ``round_tol`` is the allowed radial deviation
divided by the radius. ``roundness_mm`` is twice the largest radial deviation
of the sampled boundary, including its chords. ``slots`` gives centre, full
end-to-end length, width, axial angle in degrees modulo 180, and signed
``edge_distance_mm``. Slot clearance is the minimum distance from the fitted
axis segment to the containing outline minus the fitted cap radius.

Use ``uncertainty`` for absolute half-widths in the same units as the outputs.
``noise_mm`` is per-coordinate point standard deviation. For a mesh, supply
the measured maximum boundary sag as ``chord_error_mm``. The uncertainty
includes the larger of the declared and observed allowances. Bore and slot
fits must have geometric support in the samples. This assumes the cut sampled
the facet joins. Each fitted hole reports the sag allowance used. If the
chord span cannot be bounded from the samples, supply the measured sag or
use a finer cut. Signed edge distance and ligament use
fitted circles, with ``None`` for ligaments between parts or on the diagonal.
``other_inner_rings`` counts non-circular outlines, including slots. Invalid
cuts, the absence of a usable hole, or a search that exceeds the 5 s work
limit raise ``ValueError``.

奇数深さの輪を穴として調べる。真円度が判定できなくても円の中心と直径を返す。長穴は中心、
全長、幅、軸角、直近の親輪郭までの符号付き距離を返す。長穴の縁距離は軸線分から縁までの最短距離から半径を引く。
丸穴の縁距離とリガメントは当てはめた円に対する符号付きの寸法。
``uncertainty`` は各寸法の絶対誤差幅。``noise_mm`` は座標ごとの点雑音、
``chord_error_mm`` はメッシュの弦の最大矢高。誤差幅には、点列と指定値の大きい方を使う。
丸穴と長穴の形状は点列で判定する。弦の継ぎ目の観測が前提で、上界が得られない穴には
実測した矢高が必要。中心間距離は異なる部品間でも測る。探索時間は最大 5 秒。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_real_stereo_depth](../../../../examples/poc_real_stereo_depth.py) — `py -3.11 examples/poc_real_stereo_depth.py`
- [section_dimensions](../../../../examples/section_dimensions.py) — `py -3.11 examples/section_dimensions.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mesh_extrude_polygon](../solid/mesh_extrude_polygon.md) · [mesh_revolve_polygon](../solid/mesh_revolve_polygon.md) · [mesh_from_shape](../solid/mesh_from_shape.md) · [mesh_cut_by_plane](mesh_cut_by_plane.md) · [mesh_shadow_region](mesh_shadow_region.md) · [section_wall_thickness](section_wall_thickness.md) · [bent_sheet](bent_sheet.md)

## 同カテゴリ(`section`)

[mesh_cut_by_plane](mesh_cut_by_plane.md) · [mesh_shadow_region](mesh_shadow_region.md) · [section_wall_thickness](section_wall_thickness.md) · [bent_sheet](bent_sheet.md)

---
*Provenance: sectiondims.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
