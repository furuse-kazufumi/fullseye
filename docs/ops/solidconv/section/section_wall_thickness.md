---
op: section_wall_thickness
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

# section_wall_thickness — SOLIDCONV `section` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.section_wall_thickness(rings, *, opposite_deg: 'float' = 120.0, step_mm: 'float | None' = None, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'` (実装を直接呼ぶなら `import sectiondims; sectiondims.section_wall_thickness(rings, *, opposite_deg: 'float' = 120.0, step_mm: 'float | None' = None, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'`、台帳から引くなら `opssolidconv.get("section_wall_thickness")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

断面の対向内接円の最小・最大直径を測る / Measure opposing inscribed disks of a section in mm.

Supply closed outline rings or a closed ``mesh_cut_by_plane`` result. The two
contact radii must subtend at least ``opposite_deg``. ``min_mm`` and ``max_mm``
are disk diameters. ``min_at`` and ``max_at`` give the two contacts and
``min_centre_mm`` and ``max_centre_mm`` give the disk centres. For annotation
pass ``min_label`` or ``max_label`` as ``label_fmt`` with ``unit=""``.
``dimension`` distinguishes wall thickness from the width of a solid shape.

The segment calculation bounds entire contact intervals. Very finely faceted
circular outlines can use concentric bounds on all eligible disks. The legacy
positive ``step_mm`` argument is accepted for compatibility. ``samples`` and
``accepted`` now count candidate disks tested and accepted.

``noise_mm`` is the per-coordinate point standard deviation. Omit it to estimate
noise or set it to zero for exact points. ``chord_error_mm`` is a maximum sag
per boundary for mesh cuts. The absolute uncertainty also allows for detected
arc chords, possible intersections of observed flats at missed corners, and
numeric error. It presumes the same opposing features on the underlying
surfaces. Invalid cuts and walls within the uncertainty raise
``ValueError``. Large searches can refuse within the 5 s work limit. A cut
cannot reveal features entirely between samples.

閉じた輪の対向する接点で内接円の最小・最大直径を測る。接点、円の中心、直径のラベルを返す。
``dimension`` は肉厚と中実形状の幅を区別する。``step_mm`` は互換用で、探索は辺上の区間全体を扱う。
``noise_mm`` は座標ごとの点雑音の標準偏差。``chord_error_mm`` はメッシュの弦の最大矢高。
誤差幅は同じ対向面が存在する前提で、弦の矢高と数値誤差も含む。探索時間は最大 5 秒。未観測の形状は測れない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [section_dimensions](../../../../examples/section_dimensions.py) — `py -3.11 examples/section_dimensions.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mesh_extrude_polygon](../solid/mesh_extrude_polygon.md) · [mesh_revolve_polygon](../solid/mesh_revolve_polygon.md) · [mesh_from_shape](../solid/mesh_from_shape.md) · [mesh_cut_by_plane](mesh_cut_by_plane.md) · [mesh_shadow_region](mesh_shadow_region.md) · [section_holes](section_holes.md) · [bent_sheet](bent_sheet.md)

## 同カテゴリ(`section`)

[mesh_cut_by_plane](mesh_cut_by_plane.md) · [mesh_shadow_region](mesh_shadow_region.md) · [section_holes](section_holes.md) · [bent_sheet](bent_sheet.md)

---
*Provenance: sectiondims.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
