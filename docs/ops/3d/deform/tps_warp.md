---
op: tps_warp
dim: 3d
category: deform
in: deformation × points
out: points
gpu: なし
examples: [nonrigid_deform]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# tps_warp — 3D `deform` op

- **データ種**: `deformation × points` → `points`
- **呼び出し**: `import fullseye as fs; fs.ledger.tps_warp(model, points)` (実装を直接呼ぶなら `import deform3d; deform3d.tps_warp(model, points)`、台帳から引くなら `ops3d.get("tps_warp")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

``tps_fit`` で当てた薄板スプライン(TPS)の変形を点群に適用する。

f(x) = [1,x,y,z]·a + Σ_i w_i·U(‖x − p_i‖) を評価する。

引数:
    model: ``tps_fit`` が返した dict。
    points: (M,3)(または長さ3の1次元)。変形したい点群。

返り値:
    (M,3) 変形後の点群(入力が1次元なら (3,) を返す)。

例外:
    ValueError: model の形式不正、または points の形状不正。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [nonrigid_deform](../../../../examples_3d/nonrigid_deform.py) — `py -3.11 examples_3d/nonrigid_deform.py`

## 型が繋がる次の op(`points` を入力に取れる)

[points_to_voxel](../transform/points_to_voxel.md) · [gaussians_to_voxel](../transform/gaussians_to_voxel.md) · [estimate_point_normals](../transform/estimate_point_normals.md) · [to_points](../transform/to_points.md) · [match_points_ncc](../match_localize/match_points_ncc.md) · [match_pca](../match_pose/match_pca.md) · [find_surface_pose](../match_pose/find_surface_pose.md) · [ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md)

## 同カテゴリ(`deform`)

[tps_fit](tps_fit.md) · [register_nonrigid](register_nonrigid.md) · [register_cpd_rigid](register_cpd_rigid.md)

---
*Provenance: deform3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
