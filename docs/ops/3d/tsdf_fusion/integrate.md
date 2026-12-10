---
op: integrate
dim: 3d
category: tsdf_fusion
in: sdf × depth
out: sdf
gpu: なし
examples: [transforms_repr]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# integrate — 3D `tsdf_fusion` op

- **データ種**: `sdf × depth` → `sdf`
- **呼び出し**: `import fullseye as fs; fs.ledger.integrate(tsdf: 'np.ndarray', weight: 'np.ndarray', depth: 'np.ndarray', K, R, t, trunc: 'float', bounds: 'Optional[Bounds]' = None) -> 'None'` (実装を直接呼ぶなら `import tsdf_fusion; tsdf_fusion.integrate(tsdf: 'np.ndarray', weight: 'np.ndarray', depth: 'np.ndarray', K, R, t, trunc: 'float', bounds: 'Optional[Bounds]' = None) -> 'None'`、台帳から引くなら `ops3d.get("integrate")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

深度 1 枚を投影的 TSDF で volume に統合(in-place、重み付き移動平均)。

各 voxel 中心を (K,R,t) で射影(``X_cam = R X + t``, ``u = fx*X/Z+cx``)し、対応画素の
観測深度 ``d_meas`` と voxel のカメラ深度 ``d_voxel = Z_cam`` を比較。
``sdf = min(1, (d_meas - d_voxel)/trunc)`` を、以下すべてを満たす voxel にのみ適用:
画像内・``d_meas>0`` かつ有限・``(d_meas - d_voxel) >= -trunc``(表面より trunc 以上奥=
遮蔽領域は観測不能として **更新しない**)。この valid 集合では sdf ∈ [-1,1]。
更新: ``tsdf = (w*tsdf + sdf)/(w+1)``、``weight = w+1``(1 フレーム重み 1)。

bounds を渡すと voxel 中心を world で解釈し (K,R,t) は world→camera。bounds=None(既定)
では voxel 中心を grid-index フレーム((i+0.5,...))で解釈し (K,R,t) は grid→camera とする
(``fuse`` は bounds を渡すので world 座標で融合される)。

``tsdf`` は浮動小数の ndarray、``weight`` は浮動小数または整数の ndarray
で、どちらも in-place 更新される。整数 weight は次の +1 が型の最大値を
超える場合に ``ValueError`` とする。``fx``/``fy`` が 0 の K は断るが、
負の焦点距離は許す。R は回転に限らず、grid→camera の縮尺・異方性 voxel・
単位系の変換も受け付ける。 / 入力配列は変換せず更新する。

## 背景知識ガイド(この op の手前にある物理・規約)

- [depth_sensors](../guides/depth_sensors.md) — 深度センサの知識 — 測距原理・実機の値・欠測の出方

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [transforms_repr](../../../../examples_3d/transforms_repr.py) — `py -3.11 examples_3d/transforms_repr.py`

## 型が繋がる次の op(`sdf` を入力に取れる)

[sdf_to_occupancy](../transform/sdf_to_occupancy.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [extract_surface_points](extract_surface_points.md) · [query_distance](../occupancy/query_distance.md) · [sdf_union](../sdf_csg/sdf_union.md) · [sdf_intersect](../sdf_csg/sdf_intersect.md) · [sdf_subtract](../sdf_csg/sdf_subtract.md) · [sdf_smooth_union](../sdf_csg/sdf_smooth_union.md)

## 同カテゴリ(`tsdf_fusion`)

[fuse](fuse.md) · [extract_surface_points](extract_surface_points.md)

---
*Provenance: tsdf_fusion.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
