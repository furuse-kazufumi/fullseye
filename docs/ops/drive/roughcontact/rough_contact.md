---
op: rough_contact
dim: drive
category: roughcontact
in: matrix × scalar
out: table
gpu: なし
examples: [poc_rough_contact_scratch]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# rough_contact — DRIVE `roughcontact` op

- **データ種**: `matrix × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None, approach_mm=None, periodic=False, hardness_MPa=None, tol=1e-10, max_iter=2000)` (実装を直接呼ぶなら `import roughcontact; roughcontact.rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None, approach_mm=None, periodic=False, hardness_MPa=None, tol=1e-10, max_iter=2000)`、台帳から引くなら `opsdrive.get("rough_contact")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

向かい合う粗面の弾性接触を解き、圧力・接触面積・すき間を返す。

Solve frictionless elastic contact of facing height maps for pressure, contact area and gap.

Input heights in mm point toward the opposing surface. Square pixels take a
single pitch in mm. Give a normal force in N or an approach in mm from first
touch. Approach control requires padded edges. The two moduli (MPa) and
Poisson ratios combine as 1/E* = sum((1 - nu**2)/E). An omitted second
height map is flat and an omitted second modulus denotes a rigid body.

Results include pressure in MPa, signed gap and minimum gap in mm, contact
area in mm² and a convergence flag. The gap tolerance is relative to the
height/displacement scale. The gap error is the largest backward correction
in height needed to satisfy the discrete equilibrium, plus a roundoff allowance.
The iteration limit applies per grid. Subnormal forces or mean pressures
are refused.
The small-slope, elastic half-space model marks pressure above an optional
hardness without modeling yield. The gap is known at the measured points
only, and a scratch narrower than the pitch can fall between them.

向かい合う面の高さ [mm] を足し、等質弾性半空間の摩擦なし法線接触を解く。
ピッチ [mm] は正方画素の一値。荷重 [N] または初接触からの押し込み [mm] を
指定する。押し込み指定はパディング境界のみ。弾性率 [MPa] とポアソン比から
合成弾性率を求める。硬さ超過は表示するだけで塑性は解かない。

圧力 [MPa]、符号付きすき間とその最小値 [mm]、接触面積 [mm²]、収束を返す。
荷重または平均圧力が非正規化数になる入力は受け付けない。
すき間が分かるのは測った点だけで、ピッチより細い傷は点の間に落ちる事がある。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_rough_contact_scratch](../../../../examples/poc_rough_contact_scratch.py) — `py -3.11 examples/poc_rough_contact_scratch.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`roughcontact`)

[love_kernel](love_kernel.md)

---
*Provenance: roughcontact.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
