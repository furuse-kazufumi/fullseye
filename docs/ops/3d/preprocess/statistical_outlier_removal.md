---
op: statistical_outlier_removal
dim: 3d
category: preprocess
in: points
out: points
gpu: なし
examples: [pcl_geodesic]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# statistical_outlier_removal — 3D `preprocess` op

- **データ種**: `points` → `points`
- **呼び出し**: `import fullseye as fs; fs.ledger.statistical_outlier_removal(points, k: 'int' = 16, std_ratio: 'float' = 2.0, chunk: 'int | None' = None)` (実装を直接呼ぶなら `import pcl_filter; pcl_filter.statistical_outlier_removal(points, k: 'int' = 16, std_ratio: 'float' = 2.0, chunk: 'int | None' = None)`、台帳から引くなら `ops3d.get("statistical_outlier_removal")`)
- **台帳経由の戻り値**: `fullseye.ledger.statistical_outlier_removal(...)` は**宣言 out 型 `points` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が要るときは `fullseye.ledger.statistical_outlier_removal.raw(...)`、または `pcl_filter.statistical_outlier_removal` を直接呼ぶ。
  - 本体の返り: `(kept, mask)`
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

各点の k 近傍平均距離が大域的に外れる点を除去する(統計的外れ値除去)。

点ごとに「最も近い k 個(自分自身は除く)までの平均距離」を測り、その全点分布の
``mean + std_ratio*std`` を超える点を飛び点とみなして落とす。まばらな飛び点の掃除に
有効で、密な面上の点は残る。

Parameters
----------
points : array_like, shape (N, 3)
    入力点群。
k : int
    近傍数(既定 16)。点数が少なければ内部で ``n-1`` に丸める。
std_ratio : float
    しきい値の緩さ。大きいほど残りやすい(除去が緩い)。
chunk : int or None
    指定時は近傍照会をこの点数ずつ行う。既定 ``None`` は従来経路。

Returns
-------
filtered : ndarray, shape (M, 3)
    生き残った点(元の順序を保持)。
keep_mask : ndarray of bool, shape (N,)
    各入力点を残すか(True=残す)。``points[keep_mask]`` が ``filtered`` に等しい。

Notes
-----
点数 < 3 では統計が立たないため、全点を残す(graceful)。

空の入力(``points`` が 0 要素)は空を返す(理由: 点群の間引き・外れ値除去・ドロップアウトは結果が空になりうる。空の点群は正当な値で、連鎖の次段で止めない)。

非有限座標(NaN/±inf)は ValueError。Non-finite coordinates raise ``ValueError``.

## 背景知識ガイド(この op の手前にある物理・規約)

- [depth_sensors](../guides/depth_sensors.md) — 深度センサの知識 — 測距原理・実機の値・欠測の出方

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [pcl_geodesic](../../../../examples_3d/pcl_geodesic.py) — `py -3.11 examples_3d/pcl_geodesic.py`

## 型が繋がる次の op(`points` を入力に取れる)

[points_to_voxel](../transform/points_to_voxel.md) · [gaussians_to_voxel](../transform/gaussians_to_voxel.md) · [estimate_point_normals](../transform/estimate_point_normals.md) · [to_points](../transform/to_points.md) · [match_points_ncc](../match_localize/match_points_ncc.md) · [match_pca](../match_pose/match_pca.md) · [find_surface_pose](../match_pose/find_surface_pose.md) · [ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md)

## 同カテゴリ(`preprocess`)

[radius_outlier_removal](radius_outlier_removal.md) · [voxel_grid_downsample](voxel_grid_downsample.md) · [mls_smooth](mls_smooth.md) · [volume_downsample](volume_downsample.md)

---
*Provenance: pcl_filter.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
