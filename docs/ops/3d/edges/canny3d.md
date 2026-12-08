---
op: canny3d
dim: 3d
category: edges
in: voxel
out: voxel
gpu: なし
examples: [edges_3d]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# canny3d — 3D `edges` op

- **データ種**: `voxel` → `voxel`
- **呼び出し**: `import fullseye as fs; fs.ledger.canny3d(vol, low: 'float', high: 'float', sigma: 'float' = 1.0) -> 'np.ndarray'` (実装を直接呼ぶなら `import edges3d; edges3d.canny3d(vol, low: 'float', high: 'float', sigma: 'float' = 1.0) -> 'np.ndarray'`、台帳から引くなら `ops3d.get("canny3d")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

3D Canny エッジ検出(非最大抑制 + ヒステリシス)。

Parameters
----------
vol : (D,H,W) array
    グレー voxel。
low, high : float
    ヒステリシスの下限 / 上限閾値(勾配の大きさに対して)。0 <= low <= high, high > 0。
sigma : float
    平滑の標準偏差。

Returns
-------
edge_mask : (D,H,W) bool
    1 voxel に細線化されたエッジ。

Notes
-----
(1) gradient3d で平滑勾配を得る → (2) 勾配方向に沿った NMS(三線形補間)で局所最大を残し
→ (3) high 閾値を種に low 閾値で 26 連結を伸長。閾値は絶対値なので、対象に応じて
gmag.max() のスケールで与えるとロバスト。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [edges_3d](../../../../examples_3d/edges_3d.py) — `py -3.11 examples_3d/edges_3d.py`

## 型が繋がる次の op(`voxel` を入力に取れる)

[voxel_to_mips](../transform/voxel_to_mips.md) · [voxel_to_mesh](../transform/voxel_to_mesh.md) · [signed_distance_field](../transform/signed_distance_field.md) · [to_points](../transform/to_points.md) · [sobel3d](../feature/sobel3d.md) · [hessian3d](../feature/hessian3d.md) · [curvature_maps](../feature/curvature_maps.md) · [edt_jfa](../feature/edt_jfa.md)

## 同カテゴリ(`edges`)

[gradient3d](gradient3d.md) · [log_zero_crossings](log_zero_crossings.md) · [link_edges](link_edges.md) · [edge_points](edge_points.md)

---
*Provenance: edges3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
