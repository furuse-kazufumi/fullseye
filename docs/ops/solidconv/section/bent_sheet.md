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
version: 1.3.11  # fullseye lib version this note was generated for
---

# bent_sheet — SOLIDCONV `section` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.bent_sheet(rings, *, thickness_tol: 'float' = 0.05, k_factor: 'float | None' = None, straight_tol_deg: 'float' = 0.05, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'` (実装を直接呼ぶなら `import sectiondims; sectiondims.bent_sheet(rings, *, thickness_tol: 'float' = 0.05, k_factor: 'float | None' = None, straight_tol_deg: 'float' = 0.05, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'`、台帳から引くなら `opssolidconv.get("bent_sheet")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

曲げ板の脚と円弧を当てはめ展開長を測る / Fit bent sheet legs, arcs and developed length in mm.

Supply one closed section ring in mm or a closed ``mesh_cut_by_plane`` result.
Samples may miss the corners. The model fits both square ends, each flat, and
paired tangent arcs of a common thickness. ``thickness_tol`` is fractional and
``straight_tol_deg`` checks paired directions. Each bend gives its angle and
inner and outer radii. ``radius_source`` identifies a radius that needs the
assumption of tangency to both flats. With ``k_factor`` in [0, 1], developed
length includes the allowance at ``inner_radius_mm + k_factor*thickness_mm``.

``noise_mm`` is the per-coordinate point standard deviation. Omit it to estimate
noise or set it to zero when there is no point noise. Decimal file grids
contribute a separate coordinate allowance, reported as ``rounding_mm``.
Set ``chord_error_mm`` to the maximum boundary sag for a coarse mesh.
``uncertainty`` gives absolute half-widths. Separate bends in the same
direction need a sampled flat between them. An end face requires observed
samples between the opposing flats. Leave artificial closures unsampled.
An unobserved end gives ``None`` for its leg lengths and developed length.
Thickness remains available for a resolved outline. Invalid or ambiguous
geometry, including a 180-degree return, raises ``ValueError``.
Large searches can refuse within the 5 s work limit.

一定厚の曲げ板を二つの直角な端面、両側の直線、接線連続の円弧で当てはめる。角の点は不要。
曲げ角、内外の半径、板厚、仮想交点と接点までの脚長にそれぞれ誤差幅を返す。
``radius_source`` は半径を決めるために二つの直線との接線条件が必要な場合に明示する。
``k_factor`` を指定すると展開長も求める。雑音がゼロでも、ファイルの十進格子による丸めを ``rounding_mm`` で返す。
同方向の二つの曲げの間には観測した直線部が必要。端面には対向する面の間の実測点が必要で、人工の閉鎖辺は点を補間しない。
片端が未観測なら、その脚長と展開長は ``None`` とし、解像した板厚を返す。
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
