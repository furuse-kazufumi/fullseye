---
op: blob_distance
dim: blob
category: split
in: mask
out: image2d
gpu: あり(許可リスト)
examples: [blob_split_tour, poc_bone_trabecular_thickness, poc_compendial_particle_microscopy, poc_dense_bubble_count, poc_real_sem_metal_layer, poc_segmentation_gauntlet]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# blob_distance — BLOB `split` op

- **データ種**: `mask` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.blob_distance(region: 'Any', spacing: 'float' = 1.0) -> 'np.ndarray'` (実装を直接呼ぶなら `import blob2d; blob2d.blob_distance(region: 'Any', spacing: 'float' = 1.0) -> 'np.ndarray'`、台帳から引くなら `opsblob.get("blob_distance")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

## 使い方

前景の各画素から**いちばん近い背景まで**の距離。単位は ``spacing`` 倍。

画像の外も背景として扱う。The image exterior is background, including when
foreground touches an image edge or fills the complete image.

``scipy.ndimage.distance_transform_edt`` に画像外の背景を補ったもの。**わざわざ口を作った
理由**は、進化 op の ``distance_transform`` が最大値で正規化して返すため
(``poc_cell_counting`` の実測: 出力の最大が常に 1.0)、**画素単位の距離が
取れない**こと。分水嶺の種を作るには絶対値が要る。

Examples
--------
>>> import numpy as np
>>> m = np.zeros((21, 21), bool); m[5:16, 5:16] = True
>>> float(blob_distance(m).max())      # 11x11 の正方形の中心まで
6.0

## 詳しい使い方ガイド

- [blob_analysis ファミリ ガイド](../guides/blob_analysis.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [blob_split_tour](../../../../examples/blob_split_tour.py) — `py -3.11 examples/blob_split_tour.py`
- [poc_bone_trabecular_thickness](../../../../examples/poc_bone_trabecular_thickness.py) — `py -3.11 examples/poc_bone_trabecular_thickness.py`
- [poc_compendial_particle_microscopy](../../../../examples/poc_compendial_particle_microscopy.py) — `py -3.11 examples/poc_compendial_particle_microscopy.py`
- [poc_dense_bubble_count](../../../../examples/poc_dense_bubble_count.py) — `py -3.11 examples/poc_dense_bubble_count.py`
- [poc_real_sem_metal_layer](../../../../examples/poc_real_sem_metal_layer.py) — `py -3.11 examples/poc_real_sem_metal_layer.py`
- [poc_segmentation_gauntlet](../../../../examples/poc_segmentation_gauntlet.py) — `py -3.11 examples/poc_segmentation_gauntlet.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[blob_seeds](blob_seeds.md) · [blob_split](blob_split.md) · [blob_overlay](../extract/blob_overlay.md)

## 同カテゴリ(`split`)

[blob_seeds](blob_seeds.md) · [blob_split](blob_split.md) · [blob_count_interval](blob_count_interval.md)

---
*Provenance: blob2d.py — BLOB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
