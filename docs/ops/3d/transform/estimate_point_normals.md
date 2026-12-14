---
op: estimate_point_normals
dim: 3d
category: transform
in: points
out: normals
gpu: なし
examples: [fpfh_correspondence]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.11  # fullseye lib version this note was generated for
---

# estimate_point_normals — 3D `transform` op

- **データ種**: `points` → `normals`
- **呼び出し**: `import fullseye as fs; fs.ledger.estimate_point_normals(points, k=16, viewpoint=None)` (実装を直接呼ぶなら `import match3d; match3d.estimate_point_normals(points, k=16, viewpoint=None)`、台帳から引くなら `ops3d.get("estimate_point_normals")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

点群 (N,3) → 単位法線(局所 k 近傍共分散の最小固有ベクトル=PCA)。

FPFH/SHOT/点-面 ICP が要る法線を raw 点群から生成。向きの規約は 2 面:
**viewpoint=None(既定)= 重心から外向き**(閉じた物体の全周点群向け)/
**viewpoint 指定 = 視点(センサ)向き**(Hoppe 1992 / PCL 規約。単一視点スキャンの
可視面はセンサ側を向くのが物理的に正しい。`pointcloud.estimate_normals` と同規約)。
旧版(〜2026-08-30)は viewpoint 指定でも「視点から遠ざける」符号で、単一視点
スキャンという本来用途で全点が裏返っていた。返り値 normals (N,3)。

手順: ``cKDTree`` で各点の ``k`` 近傍(自分自身を含む。``k > N`` なら N に切り詰め)を取り、
その共分散の最小固有ベクトルを法線にする。返り値 ``(N,3)`` float64 の単位ベクトル。
``viewpoint`` は 3 次元の座標(センサ位置)。近傍の点数 ``min(k, N)`` が 3 未満(点が
1〜2 個、または ``k < 3``)なら ``ValueError`` —— 3 点未満では面が決まらない(1 点だと
共分散すら作れず、2026-10-07 までは einsum の内部エラーで落ちていた)。局所共分散の
固有値比 ``lambda1/lambda2 <= 1e-12``(尺度不変)なら法線は定義できず、その行だけ
``NaN``。``~np.isfinite(result).all(1)`` が点 mask で、理由は rank 2 未満(共線または
同一点)。未定義が全点または固定既定 50% を超えるときだけ ``ValueError`` とし、重複点・
無効点を除くか ``k`` を上げるよう案内する。戻り形と署名を保つため上限は登録 op で固定。
``k`` が小さいとノイズに弱く、大きいと角が丸まる。
既知の限界: ``lambda1/lambda2 <= 1e-12`` は数値的に厳密な rank 落ちだけを検出する。
雑音で比がしきい値を超える準共線近傍では、有限でも信頼できない法線を返し得る。
全長 10、走査線間隔 1、雑音 sigma=1e-6〜1e-3 のラインプロファイラ(k=5/20)では
1600/1600 行が有限のまま、真値との角度誤差中央値を 43〜44 度と実測した。
後段: ``icp_point2plane`` の ``dst_normals``、``render_shaded`` 用の法線、``normals_to_egi``。
``pointcloud.estimate_normals``(台帳 ``estimate_normals``)と同じ規約。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [fpfh_correspondence](../../../../examples_3d/fpfh_correspondence.py) — `py -3.11 examples_3d/fpfh_correspondence.py`

## 型が繋がる次の op(`normals` を入力に取れる)

[icp_point2plane](../refine/icp_point2plane.md) · [compute_fpfh](../feature_register/compute_fpfh.md) · [shot_descriptor](../feature_register/shot_descriptor.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [reflect](../optics/reflect.md) · [refract](../optics/refract.md) · [normal_consistency](../metrics/normal_consistency.md) · [ransac_cylinder](../robust_fit/ransac_cylinder.md)

## 同カテゴリ(`transform`)

[points_to_voxel](points_to_voxel.md) · [gaussians_to_voxel](gaussians_to_voxel.md) · [mesh_to_voxel](mesh_to_voxel.md) · [mesh_to_points](mesh_to_points.md) · [depth_to_points](depth_to_points.md) · [voxel_to_mips](voxel_to_mips.md) · [voxel_to_mesh](voxel_to_mesh.md) · [tsdf_from_depth](tsdf_from_depth.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
