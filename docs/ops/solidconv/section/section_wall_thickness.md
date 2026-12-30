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
version: 1.4.2  # fullseye lib version this note was generated for
---

# section_wall_thickness — SOLIDCONV `section` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.section_wall_thickness(rings, *, opposite_deg: 'float' = 120.0, step_mm: 'float | None' = None, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'` (実装を直接呼ぶなら `import sectiondims; sectiondims.section_wall_thickness(rings, *, opposite_deg: 'float' = 120.0, step_mm: 'float | None' = None, noise_mm: 'float | None' = None, chord_error_mm: 'float' = 0.0) -> 'dict'`、台帳から引くなら `opssolidconv.get("section_wall_thickness")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

断面の対向内接円の最小・最大直径を測る / Measure opposing inscribed disks of a section in mm.
点雑音が標本間隔に近いときは測定精度を上げる。 / Improve point accuracy if jitter is comparable to sample spacing.

Supply closed outline rings or a closed ``mesh_cut_by_plane`` result. Draw a
disk inside the material and draw rays from its centre to its contact points.
It qualifies if any pair of rays subtends at least ``opposite_deg``. Contacts
at re-entrant corners count under the same rule. ``min_mm`` and ``max_mm``
give the diameter of an inscribed circle between facing walls, which can
differ from the distance measured perpendicular to a centre line on tapered
walls and at frame corners. ``min_at`` and ``max_at`` give the two contacts and
``min_centre_mm`` and ``max_centre_mm`` give the disk centres. For annotation
pass ``min_label`` or ``max_label`` as ``label_fmt`` with ``unit=""``.
``dimension`` distinguishes wall thickness around a void or along a resolved
sheet from the width of a solid shape. A resolved bend measures thickness
from paired tangent faces, including when the samples miss part of an arc.
``burrs`` locates small outward projections on or between supported flats.
A corner entry has ``kind`` equal to ``corner`` or ``possible_corner``.
``min_with_burr_mm`` includes the tip and ``min_without_burr_mm`` is the
separate minimum after extending the supported flats underneath it.
A sharp material corner with opposed flanks has a zero infimum at its
tip, including a burr at the corner of a sheet end. When a measured opening
could cross the angle limit, the minimum interval can include both the tip
and the smallest disk away from it.

The segment calculation bounds entire contact intervals. Very finely faceted
circular outlines can use concentric bounds on all eligible disks. A dense
noisy tube can report fitted contacts on the convex envelopes of the rings
(``contact_source="convex-envelope"``) and an interval reaching zero for the
minimum. The legacy
positive ``step_mm`` argument is accepted for compatibility. ``samples`` and
``accepted`` now count candidate disks tested and accepted.

``noise_mm`` is the per-coordinate point standard deviation. Omit it to estimate
noise or set it to zero for exact points. A cut with insufficient data to
estimate noise requires a declaration. ``chord_error_mm`` is a maximum sag
per boundary for mesh cuts. Independent jitter averages down on a resolved
flat plate. Burrs, correlated error and unresolved corners can limit accuracy.
At a missed corner the adjacent flats bound the location of the sharp and
the result covers the chord and material envelopes.
The point noise and chord sag contribute separately. The interval includes
sag inferred from supported minor arcs on outer boundaries, holes, islands,
and rounded ends. Bounds are applied to each component before combining
extrema. Supply ``chord_error_mm`` if the arc span cannot be resolved or the
samples cannot support the minor arc model. The minimum interval can extend
to zero when the flanks of a possible burr are unresolved.
Wide clipped corners require samples on both adjoining flats. An uncertain
corner that supports a minimum or maximum contact raises ``ValueError``.
It presumes the same opposing features and topology on the underlying
surfaces. On a shape with sharp corners, very small noise (0.002 mm or less) can
widen the interval of the minimum down to zero. The maximum hardly changes.
Unbounded corners, invalid cuts and walls within uncertainty raise
``ValueError``. Large searches can refuse within the 5 s work limit. A cut
cannot reveal features entirely between samples.

閉じた輪の対向する接点で内接円の最小・最大直径を測る。接点、円の中心、直径のラベルを返す。
材料内の円の中心から二接点への開きが ``opposite_deg`` 以上なら対象とし、凹角の接点にも同じ規則を使う。
接触角が閾値をまたぎ得る場合は、先端と先端以外の最小円を誤差幅に含めることがある。
密な円管では凸包上の推定接点を返すことがある。雑音下で先端を除外できなければ最小値の区間はゼロまで含める。
``dimension`` は肉厚と中実形状の幅を区別する。``step_mm`` は互換用で、探索は辺上の区間全体を扱う。
``noise_mm`` は座標ごとの点雑音の標準偏差。``chord_error_mm`` はメッシュの弦の最大矢高。
雑音を推定できない場合は値の指定が必要。未観測の角は両側の平面を交差させ、誤差幅に弦と角の範囲を含める。
解像できる曲げ板の肉厚は、円弧の点が欠けても対向する接線連続面から求める。
厚さは対向する壁に接する内接円の直径で、テーパー壁や枠の角では中心線に垂直な距離と異なる。
平坦部や角のバリは位置と高さを返す。角のバリの ``kind`` は ``corner`` または ``possible_corner``。
バリを含む最小値と、周囲の平面を延長したバリを除く最小値を別に返す。鋭角で対向面があれば先端の下限はゼロ。
点雑音と、外周・穴・島・丸い端部の円弧から得た弦の矢高を、成分ごとの誤差幅に別々に含める。
円弧の間隔を解像できない場合や小円弧の仮定が使えない場合は ``chord_error_mm`` を指定する。
バリの側面が解像しない場合は最小値の下限にゼロを含める。
角の立った形では、ごく小さな雑音(0.002 mm 以下)でも最小の厚さの幅がゼロまで広がる事がある。最大の厚さはほぼ変わらない。
解像した平板では独立な点雑音を平均する。バリ、相関する誤差、未解像の角は精度を制限する。
長く欠けた角の推定には隣接する両方の平面の標本が必要。最小・最大の接点を支える角が未確定なら
``ValueError``。対向面や輪の包含関係が変わる場合は測れない。探索時間は最大 5 秒。未観測の形状は測れない。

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
