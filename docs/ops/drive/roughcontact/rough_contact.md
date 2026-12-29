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
version: 1.3.11  # fullseye lib version this note was generated for
---

# rough_contact — DRIVE `roughcontact` op

- **データ種**: `matrix × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None, approach_mm=None, periodic=False, hardness_MPa=None, leak_from='left', tol=1e-10, max_iter=2000, height_noise_mm=0.0)` (実装を直接呼ぶなら `import roughcontact; roughcontact.rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None, approach_mm=None, periodic=False, hardness_MPa=None, leak_from='left', tol=1e-10, max_iter=2000, height_noise_mm=0.0)`、台帳から引くなら `opsdrive.get("rough_contact")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

向かい合う粗面の弾性接触を解き、測定ピッチと高さ誤差を考慮して流路を判定する。

Solve frictionless elastic contact of facing height maps and check for a sampled leak.

Input heights in mm point toward the opposing surface. Square pixels take a
single pitch in mm. Give a normal force in N or an approach in mm from first
touch. Approach control requires padded edges. The two moduli (MPa) and
Poisson ratios combine as 1/E* = sum((1 - nu**2)/E). An omitted second
height map is flat and an omitted second modulus denotes a rigid body.

Results include pressure in MPa, signed gap and minimum gap in mm, contact
area in mm² and a convergence flag. The gap tolerance is relative to the
height/displacement scale. The gap error is the largest backward correction
in height needed to satisfy the discrete equilibrium, plus a roundoff allowance.
The iteration limit applies per grid.
The small-slope, elastic half-space model marks pressure above an optional
hardness without modeling yield.

The leak status is "path found", "sealed", or "not resolved". Four-neighbour
crossings above the gap error plus the declared absolute composite height
noise (mm) are reported. Under approach control the noise allowance also
covers the first-touch datum. A seal needs a contact barrier on both the measured
grid and a separately solved half-pitch grid of bilinear cell-centre heights
(edge heights extended constantly for padding, wrapped for periodicity).
Closure allows possible diagonal openings and requires a pressure reserve
sufficient for the combined gap error and height noise. The reported seal
margin is the smaller worst-route reserve on the two grids. The legacy
"connected" flag only indicates a found path.

Periodic elasticity and interpolation wrap. A leak crosses a single cell
from inlet to outlet, wrapping across the transverse seam. The cut
inlet/outlet faces act as reservoirs and terminate the search in the flow direction.
A seal applies to the sampled model at a declared width limit of two
measured pitches. A groove narrower than the sampling of the measured
picture cannot be ruled out. An unresolved result locates a bottleneck and
gives its transverse possibly-open width in measured pixels and mm, with
a target measurement pitch for that width. The coordinates use (row, column)
with the first measured pixel centre as the origin. For a specific narrower
groove of width w, measure at pitch at most w/2 and with sufficient vertical precision.

向かい合う面の高さ [mm] を足し、等質弾性半空間の摩擦なし法線接触を解く。
ピッチ [mm] は正方画素の一値。荷重 [N] または初接触からの押し込み [mm] を
指定する。押し込み指定はパディング境界のみ。弾性率 [MPa] とポアソン比から
合成弾性率を求める。硬さ超過は表示するだけで塑性は解かない。

圧力 [MPa]、符号付きすき間とその最小値 [mm]、接触面積 [mm²]、収束を返す。
流路は "path found"（開通）、"sealed"（閉塞）、"not resolved"（判定不能）。
実測格子とセル中心を双線形補間した半ピッチ格子の両方で、圧縮の余裕が解の
すき間誤差と合成高さ雑音の上限 [mm] を越える場合に閉塞と判定する。
周期境界では流れと直交する継ぎ目も探索する。測定ピッチより細い溝は排除
できない。判定不能のときは絞り位置、横断幅 [px, mm]、必要な測定ピッチを返す。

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
