---
op: gaussian_puff
dim: drive
category: smoke_transport
in: any × scalar × any × scalar
out: any
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# gaussian_puff — DRIVE `smoke_transport` op

- **データ種**: `any × scalar × any × scalar` → `any`
- **呼び出し**: `import fullseye as fs; fs.ledger.gaussian_puff(shape, cell_size_m, centre_m, sigma_m, total=1.0)` (実装を直接呼ぶなら `import scalartransport; scalartransport.gaussian_puff(shape, cell_size_m, centre_m, sigma_m, total=1.0)`、台帳から引くなら `opsdrive.get("gaussian_puff")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

A Gaussian puff on a grid of cells (the closed form of a point release after spreading) -> array.

``shape``: the grid (2 or 3 axes). ``centre_m``: the centre per axis, measured from the centre of cell 0 (cell
centres at integer multiples of ``cell_size_m``). ``sigma_m``: the standard deviation per axis (one number for
all). ``total``: the amount. Each value is the mean over its cell (amount per m^2 or m^3), so ``values.sum() * cell
volume`` is the part of ``total`` that lies on the grid, also for a puff thinner than a cell. ``cell_size_m``: one
number or one per axis. A puff of
``sigma_0`` released at ``x_0`` in a uniform flow ``u`` with diffusivity ``D`` is, at time ``t``, the puff at
``x_0 + u t`` with ``sigma^2 = sigma_0^2 + 2 D t`` (unbounded space).

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`any` を入力に取れる)

[course_crank](../course/course_crank.md) · [course_s_curve](../course/course_s_curve.md) · [course_turnaround](../course/course_turnaround.md) · [course_slope](../course/course_slope.md) · [course_intersection](../course/course_intersection.md) · [course_parallel_parking](../course/course_parallel_parking.md) · [course_crossing](../course/course_crossing.md) · [course_road](../course/course_road.md)

## 同カテゴリ(`smoke_transport`)

[scalar_transport_2d](scalar_transport_2d.md) · [scalar_transport_3d](scalar_transport_3d.md)

---
*Provenance: scalartransport.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
