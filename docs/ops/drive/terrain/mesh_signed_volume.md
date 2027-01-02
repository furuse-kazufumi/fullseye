---
op: mesh_signed_volume
dim: drive
category: terrain
in: points × matrix
out: scalar
gpu: なし
examples: [poc_world_terrain]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# mesh_signed_volume — DRIVE `terrain` op

- **データ種**: `points × matrix` → `scalar`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_signed_volume(V, F) -> 'float'` (実装を直接呼ぶなら `import driveterrain; driveterrain.mesh_signed_volume(V, F) -> 'float'`、台帳から引くなら `opsdrive.get("mesh_signed_volume")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

閉じたメッシュの符号つき体積(発散定理: Σ v₀·(v₁×v₂)/6、外向きで正)。

面の向きが混ざっていれば、少ないほうの面を裏返してから計算し、その数を ``UserWarning`` で知らせる。
速さのため、次の場合の混ざりは**見つけない**(知らせなしで、そのままの和を返す): STL のばらの三角形のように頂点を共有しない網、
奇数枚の面が使う辺のある網(開いた網・仕切り壁)、同じ頂点を正と負の番号で混ぜて指す網。前の 2 つは :func:`mesh_props.mesh_volume` が
知らせる(負の番号は ValueError で断る)。向きの決め方も :func:`mesh_props.mesh_volume` と同じ。
空の入力(``V`` が 0 要素)は ValueError。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_world_terrain](../../../../examples/poc_world_terrain.py) — `py -3.11 examples/poc_world_terrain.py`

## 型が繋がる次の op(`scalar` を入力に取れる)

[spin_from_marker_sequence](../balltrack/spin_from_marker_sequence.md) · [carla_transform_matrix](../carla/carla_transform_matrix.md) · [carla_pose_to_world](../carla/carla_pose_to_world.md) · [carla_camera_pose](../carla/carla_camera_pose.md) · [carla_xy_yaw](../carla/carla_xy_yaw.md) · [carla_scene_load](../carla/carla_scene_load.md) · [town_chain](../town/town_chain.md) · [osm_parse](../japan/osm_parse.md)

## 同カテゴリ(`terrain`)

[perlin2](perlin2.md) · [fbm_params](fbm_params.md) · [fbm_height](fbm_height.md) · [fbm_gradient](fbm_gradient.md) · [radial_periodogram](radial_periodogram.md) · [spectral_slope](spectral_slope.md) · [course_distance](course_distance.md) · [terrain_params](terrain_params.md)

---
*Provenance: driveterrain.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
