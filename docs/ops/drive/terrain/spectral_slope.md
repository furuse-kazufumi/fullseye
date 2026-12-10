---
op: spectral_slope
dim: drive
category: terrain
in: image2d
out: table
gpu: なし
examples: [poc_world_terrain]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# spectral_slope — DRIVE `terrain` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.spectral_slope(field, dx: 'float', f_lo: 'float', f_hi: 'float', n_bins: 'int' = 48) -> 'dict'` (実装を直接呼ぶなら `import driveterrain; driveterrain.spectral_slope(field, dx: 'float', f_lo: 'float', f_hi: 'float', n_bins: 'int' = 48) -> 'dict'`、台帳から引くなら `opsdrive.get("spectral_slope")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

動径周期図の log–log 直線当てはめ: ``{"beta", "intercept", "n"}``(power ∝ f^{−beta})。

定理: fBm 面(H)なら β = 2H + 2(Saupe 1988)。``field`` は有限値だけを受け付ける。
The delegated periodogram rejects NaN and ±inf with ``ValueError`` before fitting.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_world_terrain](../../../../examples/poc_world_terrain.py) — `py -3.11 examples/poc_world_terrain.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`terrain`)

[perlin2](perlin2.md) · [fbm_params](fbm_params.md) · [fbm_height](fbm_height.md) · [fbm_gradient](fbm_gradient.md) · [radial_periodogram](radial_periodogram.md) · [course_distance](course_distance.md) · [terrain_params](terrain_params.md) · [terrain_height](terrain_height.md)

---
*Provenance: driveterrain.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
