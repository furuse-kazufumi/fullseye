---
op: link_edges
dim: 3d
category: edges
in: voxel
out: voxel
gpu: なし
examples: [sensor_seg]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# link_edges — 3D `edges` op

- **データ種**: `voxel` → `voxel`
- **呼び出し**: `import fullseye as fs; fs.ledger.link_edges(edge_mask)` (実装を直接呼ぶなら `import edges3d; edges3d.link_edges(edge_mask)`、台帳から引くなら `ops3d.get("link_edges")`)
- **台帳経由の戻り値**: `fullseye.ledger.link_edges(...)` は**宣言 out 型 `voxel` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が要るときは `fullseye.ledger.link_edges.raw(...)`、または `edges3d.link_edges` を直接呼ぶ。
  - 本体の返り: `(linked, n)`
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

エッジ mask を 26 近傍で連結成分ラベリングする。

Parameters
----------
edge_mask : (D,H,W) bool

Returns
-------
labels : (D,H,W) int
    各 voxel の成分ラベル(背景 = 0、成分 = 1..n)。
n : int
    連結成分数。

Notes
-----
26 連結(3x3x3 の全近傍)。断片化したエッジ片を 1 本の曲線 / 閉曲面としてまとめ、
下流の Hough / chamfer で成分単位に扱えるようにする。

空の入力(``edge_mask`` が 0 要素)は ValueError。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [sensor_seg](../../../../examples_3d/sensor_seg.py) — `py -3.11 examples_3d/sensor_seg.py`

## 型が繋がる次の op(`voxel` を入力に取れる)

[voxel_to_mips](../transform/voxel_to_mips.md) · [voxel_to_mesh](../transform/voxel_to_mesh.md) · [signed_distance_field](../transform/signed_distance_field.md) · [to_points](../transform/to_points.md) · [sobel3d](../feature/sobel3d.md) · [hessian3d](../feature/hessian3d.md) · [curvature_maps](../feature/curvature_maps.md) · [edt_jfa](../feature/edt_jfa.md)

## 同カテゴリ(`edges`)

[gradient3d](gradient3d.md) · [canny3d](canny3d.md) · [log_zero_crossings](log_zero_crossings.md) · [edge_points](edge_points.md)

---
*Provenance: edges3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
