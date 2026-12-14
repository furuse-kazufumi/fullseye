---
op: estimate_normals
dim: 3d
category: curvature
in: points
out: normals
gpu: なし
examples: [cylinder_axis_metrology, feature_register, oriented_normals]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.11  # fullseye lib version this note was generated for
---

# estimate_normals — 3D `curvature` op

- **データ種**: `points` → `normals`
- **呼び出し**: `import fullseye as fs; fs.ledger.estimate_normals(points, k=25, *, method='exact')` (実装を直接呼ぶなら `import curvature3d; curvature3d.estimate_normals(points, k=25, *, method='exact')`、台帳から引くなら `ops3d.get("estimate_normals")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

外向き(近傍重心から離れる)に統一した点群法線。→ (N,3)。

手順(各点、Python ループ): ``cKDTree`` で自身を含む k+1 近傍(k は N-1 に切り詰め)を取り、クエリ点を原点にした近傍座標の散布行列 ``local.T @ local`` の最小固有ベクトルを法線にする(単位長)。向きは「近傍重心との内積が正なら反転」= 近傍重心から離れる側に揃える。

- 局所共分散の固有値比 ``lambda1/lambda2 <= 1e-12``(尺度不変)なら法線は定義できず、
  その行だけ ``NaN``。``~np.isfinite(result).all(1)`` が点 mask で、理由は rank 2 未満
  (共線または同一点)。未定義が全点または固定既定 50% を超えるときだけ ``ValueError``
  とし、重複点・無効点を除くか ``k`` を上げるよう案内する。戻り形と署名を保つため上限は
  登録 op で固定。近傍が 5 点未満では二次曲面でなく共分散 PCA から法線だけを推定する。
- 既知の限界: ``lambda1/lambda2 <= 1e-12`` は数値的に厳密な rank 落ちだけを検出する。
  雑音で比がしきい値を超える準共線近傍では、有限でも信頼できない法線を返し得る。
  全長 10、走査線間隔 1、雑音 sigma=1e-6〜1e-3 のラインプロファイラ(k=5/20)では
  1600/1600 行が有限のまま、真値との角度誤差中央値を 44〜46 度と実測した。
- 向き付けは局所ヒューリスティクスで、閉じた凸形状なら外向きだが、開いた面・薄板・凹部では隣接点どうしで向きが食い違い得る(大域一貫性は保証しない)。大域的に揃えるには ``orient_normals`` に通すか、最初から ``estimate_oriented_normals`` を使う。organized 深度画像なら ``normals_from_depth`` が視点向きで速い。
- 返り値は float64 (N,3)。``k`` 既定 25。決定論的。
- 内部は ``principal_curvatures`` と同じ計算を通る(法線推定にも二次曲面フィットまで走る)ので、点数が多いと遅い。

## 背景知識ガイド(この op の手前にある物理・規約)

- [blas_threads_and_memory](../../math/guides/blas_threads_and_memory.md) — 行列分解が遅い理由の知識 — BLAS スレッド・キャッシュ・メモリ配置

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cylinder_axis_metrology](../../../../examples_3d/cylinder_axis_metrology.py) — `py -3.11 examples_3d/cylinder_axis_metrology.py`
- [feature_register](../../../../examples_3d/feature_register.py) — `py -3.11 examples_3d/feature_register.py`
- [oriented_normals](../../../../examples_3d/oriented_normals.py) — `py -3.11 examples_3d/oriented_normals.py`

## 型が繋がる次の op(`normals` を入力に取れる)

[icp_point2plane](../refine/icp_point2plane.md) · [compute_fpfh](../feature_register/compute_fpfh.md) · [shot_descriptor](../feature_register/shot_descriptor.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [reflect](../optics/reflect.md) · [refract](../optics/refract.md) · [normal_consistency](../metrics/normal_consistency.md) · [ransac_cylinder](../robust_fit/ransac_cylinder.md)

## 同カテゴリ(`curvature`)

[principal_curvatures](principal_curvatures.md) · [mean_curvature](mean_curvature.md) · [gaussian_curvature](gaussian_curvature.md) · [shape_index](shape_index.md)

---
*Provenance: curvature3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
