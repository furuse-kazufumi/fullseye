---
op: euclidean_cluster
dim: 3d
category: segment
in: points
out: labels
gpu: なし
examples: [object_segmentation, select_points_by_condition]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# euclidean_cluster — 3D `segment` op

- **データ種**: `points` → `labels`
- **呼び出し**: `import fullseye as fs; fs.ledger.euclidean_cluster(points, tol: 'float', min_size: 'int' = 10) -> 'np.ndarray'` (実装を直接呼ぶなら `import segment3d; segment3d.euclidean_cluster(points, tol: 'float', min_size: 'int' = 10) -> 'np.ndarray'`、台帳から引くなら `ops3d.get("euclidean_cluster")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

半径 tol の近接グラフの連結成分で距離クラスタリング(-1=ノイズ)。

互いに ``tol`` 以内の点を(推移的に)同一クラスタへ束ねる。空間的に離れた物体が
別クラスタになる(接地面除去後の「どの塊が掴める物か」の分離に使う)。連結成分のうち
``min_size`` 未満のものはノイズとして -1。ラベルはクラスタサイズ降順で 0,1,2,...
(決定論)。

Args:
    points: (N,3) 点群。
    tol: 同一クラスタとみなす近接半径(距離、要 > 0)。
    min_size: これ未満の連結成分はノイズ(-1)。

Returns:
    labels: (N,) int。0..(n_clusters-1) がクラスタ、-1 がノイズ。空入力は shape (0,)。

空の入力(``points`` が 0 要素)は空を返す(理由: 空の点群には割り当てる点が無く、長さ 0 のラベル列が正しい答え。前段のフィルタが空を出しうる)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [object_segmentation](../../../../examples_3d/object_segmentation.py) — `py -3.11 examples_3d/object_segmentation.py`
- [select_points_by_condition](../../../../examples_3d/select_points_by_condition.py) — `py -3.11 examples_3d/select_points_by_condition.py`

## 型が繋がる次の op(`labels` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [vol_region_props](../regionprops/vol_region_props.md)

## 同カテゴリ(`segment`)

[region_growing](region_growing.md) · [plane_segmentation](plane_segmentation.md) · [vol_watershed](vol_watershed.md)

---
*Provenance: segment3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
