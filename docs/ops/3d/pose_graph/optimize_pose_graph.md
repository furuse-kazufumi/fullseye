---
op: optimize_pose_graph
dim: 3d
category: pose_graph
in: pose
out: table
gpu: なし
examples: [pose_graph_slam]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.8  # fullseye lib version this note was generated for
---

# optimize_pose_graph — 3D `pose_graph` op

- **データ種**: `pose` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.optimize_pose_graph(poses_init, edges, fix_first=True, max_iter=200)` (実装を直接呼ぶなら `import pose_graph; pose_graph.optimize_pose_graph(poses_init, edges, fix_first=True, max_iter=200)`、台帳から引くなら `ops3d.get("optimize_pose_graph")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

相対姿勢制約 + ループ閉じから大域姿勢を最適化。→ dict{poses, rmse, cost}。

poses_init (N,6)=[rvec|t] の初期推定(ドリフトあり)、edges の相対姿勢制約を満たすよう最適化。
fix_first=True で先頭ノードを固定し gauge を除く。

- ``edges``: ``(i, j, rvec_ij, t_ij[, w_rot, w_trans])`` のリスト。``(rvec_ij, t_ij)`` は「i から
  見た j」= ``T_i⁻¹ ∘ T_j`` の計測値(``relative_pose`` と同じ規約)。オドメトリ (i, i+1) と
  ループ閉じ(離れた i, j)を同じ形で混ぜてよい。重みは残差に ``sqrt(w)`` を掛ける(省略時 1)。
- 各エッジの残差は ``measured⁻¹ ∘ predicted`` を回転ベクトル + 並進の 6 次元にしたもので、
  ``scipy.optimize.least_squares`` で最小化する。残差数が変数以上なら ``lm``、
  ``fix_first=False`` などで未知数の方が多ければ ``trf`` を使う
  (``max_nfev = max_iter × パラメータ数``)。
- 返り値: ``poses`` (N,6)(``fix_first`` なら先頭は初期値のまま)、``rmse`` =
  ``mean_edge_error(poses, edges)``、``cost`` = 最終コスト(残差 2 乗和の 1/2)。

fail-closed: ノード数 < 2、エッジ 0 本、エッジの添字が ``[0, N)`` を外れる(負の添字の黙った
折り返しも拒否)場合は ``ValueError``。``fix_first=False`` にすると gauge が残り解は一意でない
(solver は初期値近くの 1 つを返す)。回転は rad、並進は座標の単位で、両者を同じ残差ベクトルに
並べるため単位が大きく違うときは重みで揃える。3D 点も観測画素も使わない(それらを含めて
最適化するのは ``bundle_adjust``)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [pose_graph_slam](../../../../examples_3d/pose_graph_slam.py) — `py -3.11 examples_3d/pose_graph_slam.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`pose_graph`)

[relative_pose](relative_pose.md) · [mean_edge_error](mean_edge_error.md)

---
*Provenance: pose_graph.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
