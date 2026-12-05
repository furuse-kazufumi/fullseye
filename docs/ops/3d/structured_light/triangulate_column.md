---
op: triangulate_column
dim: 3d
category: structured_light
in: image2d
out: depth
gpu: あり(許可リスト)
examples: [structured_light_scan]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.2  # fullseye lib version this note was generated for
---

# triangulate_column — 3D `structured_light` op

- **データ種**: `image2d` → `depth`
- **呼び出し**: `import fullseye as fs; fs.ledger.triangulate_column(column, k_cam, k_proj, rot, trans) -> 'np.ndarray'` (実装を直接呼ぶなら `import fringe; fringe.triangulate_column(column, k_cam, k_proj, rot, trans) -> 'np.ndarray'`、台帳から引くなら `ops3d.get("triangulate_column")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

## 使い方

各カメラ画素の「投影機コラム番号」から深度 Z を三角測量する(構造化光の最終段)。

構造化光スキャナの幾何そのもの: カメラ画素 (u,v) は 1 本の視線を張り、投影機のコラム
番号 u_p は 1 枚の平面(投影機中心とそのコラムを含む平面)を張る。視線と平面の交点が
表面の 3D 点で、そのカメラ系 Z が深度になる。**閉じた式**なので反復も最適化も要らない。

column: (H, W) の投影機コラム番号(**サブピクセル実数**)。位相から出した値をそのまま
        渡せる。NaN = 未確定画素(出力も NaN)。
k_cam:  カメラ内部行列 3x3(fx, fy, cx, cy[, skew])。画素中心は整数座標
        (`render3d.render_mesh` / `camera.depth_to_points` と同じ約束)。
k_proj: 投影機内部行列 3x3。使うのは第 0 行(コラム方向)と第 2 行だけ。
rot:    3x3 回転。カメラ系 → 投影機系(X_proj = rot·X_cam + trans)。
        ``max(abs(rot.T @ rot - I))`` と ``abs(det(rot) - 1)`` がそれぞれ
        ``1e-5`` 以下の有限な正回転だけを受け付ける。6 桁で保存した校正値は
        通るが、5 桁以下で丸めた値は断ることがある。入力を最近傍の回転へ
        射影せず、そのまま使う。/ A finite proper rotation is required;
        both errors must be at most ``1e-5``. Six-decimal calibration values
        are accepted, but five-decimal-or-coarser values may be rejected.
trans:  長さ 3 の並進(同上、単位はシーンと同じ)。**ゼロベクトルは禁止**
        (基線 0 = カメラと投影機が同一点。平面と視線が交わらず深度が定義できない)。

返り値: (H, W) float64 の深度マップ(カメラ前方の Z、`render_mesh` の depth と同じ量)。
        交点が後方(Z<=0)や視線が平面と平行な画素は NaN。

導出: X_cam = Z·d(d = K_cam⁻¹[u,v,1])。投影機側のコラム条件は
(K_proj[0] − u_p·K_proj[2])·X_proj = 0。X_proj = rot·X_cam + trans を代入して
Z について解くと Z = −(a·trans) / (a·(rot·d))、a = K_proj[0] − u_p·K_proj[2]。

Raises: 形状・行列不正、許容差を超える ``rot``、基線ゼロ、特異なカメラ行列で
        ValueError。``rot`` を保存し直す場合は 6 桁以上を使うか、渡す前に
        SVD の ``U @ Vt`` で最近傍の回転へ射影する。

来歴(公開文献): 光線と平面の交点による構造化光三角測量 — Hartley & Zisserman,
*Multiple View Geometry* 2nd ed. §12(射影幾何の交わり)/ Salvi et al.,
*Pattern Recognition* 43 2010(構造化光パターンの分類と復号)。

空の入力(``column`` が 0 要素)は ValueError。

## 背景知識ガイド(この op の手前にある物理・規約)

- [depth_sensors](../guides/depth_sensors.md) — 深度センサの知識 — 測距原理・実機の値・欠測の出方

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [structured_light_scan](../../../../examples_3d/structured_light_scan.py) — `py -3.11 examples_3d/structured_light_scan.py`

## 型が繋がる次の op(`depth` を入力に取れる)

[depth_to_points](../transform/depth_to_points.md) · [tsdf_from_depth](../transform/tsdf_from_depth.md) · [to_points](../transform/to_points.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [depth_to_organized_points](../range_image/depth_to_organized_points.md) · [normals_from_depth](../range_image/normals_from_depth.md) · [occlusion_edges](../range_image/occlusion_edges.md) · [bearing_angle_image](../range_image/bearing_angle_image.md)

## 同カテゴリ(`structured_light`)

[wrapped_phase](wrapped_phase.md) · [unwrap_phase_2d](unwrap_phase_2d.md) · [graycode_decode](graycode_decode.md) · [decode_fringe](decode_fringe.md) · [fringe_ftp_phase](fringe_ftp_phase.md) · [depth_from_focus](depth_from_focus.md) · [synthesize_fringes](synthesize_fringes.md) · [absolute_phase](absolute_phase.md)

---
*Provenance: fringe.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
