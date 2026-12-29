---
op: bilateral_filter_depth
dim: 3d
category: depth_denoise
in: depth
out: depth
gpu: あり(許可リスト)
examples: [depth_denoise]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# bilateral_filter_depth — 3D `depth_denoise` op

- **データ種**: `depth` → `depth`
- **呼び出し**: `import fullseye as fs; fs.ledger.bilateral_filter_depth(depth: 'np.ndarray', spatial_sigma: 'float', range_sigma: 'float', *, invalid: 'float | None' = 0.0, truncate: 'float' = 3.0, chunk: 'int | None' = 64) -> 'np.ndarray'` (実装を直接呼ぶなら `import depth_bilateral; depth_bilateral.bilateral_filter_depth(depth: 'np.ndarray', spatial_sigma: 'float', range_sigma: 'float', *, invalid: 'float | None' = 0.0, truncate: 'float' = 3.0, chunk: 'int | None' = 64) -> 'np.ndarray'`、台帳から引くなら `ops3d.get("bilateral_filter_depth")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

## 使い方

深度画像の bilateral filter(段差保存デノイズ)。→ float64 (H,W)。

range 重みは深度自身の差で作る。無効画素(非有限 or sentinel=invalid)は近傍として寄与せず、
中心が無効なら元値のまま(穴埋めは :func:`fill_holes` の役目)。spatial_sigma は画素単位、
range_sigma は深度値の単位(段差 > range_sigma なら段差を跨がず、ノイズ std < range_sigma
ならノイズを平滑する)。truncate=3 でガウス窓半径 = ceil(3*spatial_sigma)。
``chunk`` は行タイルごとに処理してピーク メモリを抑える(計算も出力も変えない)。既定 64 は
速度を落とさない実測値で、調整するか ``None``(1 タイル = 従来経路)も渡せる。

## 背景知識ガイド(この op の手前にある物理・規約)

- [blender_interop](../guides/blender_interop.md) — Blender との併用 — 形を作って fullseye で測る(軸・単位・正解データの罠)
- [depth_sensors](../guides/depth_sensors.md) — 深度センサの知識 — 測距原理・実機の値・欠測の出方

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [depth_denoise](../../../../examples_3d/depth_denoise.py) — `py -3.11 examples_3d/depth_denoise.py`

## 型が繋がる次の op(`depth` を入力に取れる)

[depth_to_points](../transform/depth_to_points.md) · [tsdf_from_depth](../transform/tsdf_from_depth.md) · [to_points](../transform/to_points.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [depth_to_organized_points](../range_image/depth_to_organized_points.md) · [normals_from_depth](../range_image/normals_from_depth.md) · [occlusion_edges](../range_image/occlusion_edges.md) · [bearing_angle_image](../range_image/bearing_angle_image.md)

## 同カテゴリ(`depth_denoise`)

[joint_bilateral](joint_bilateral.md) · [fill_holes](fill_holes.md) · [depth_complete](depth_complete.md)

---
*Provenance: depth_bilateral.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
