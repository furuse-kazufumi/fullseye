---
op: morph_tophat3d
dim: 3d
category: morphology
in: voxel
out: voxel
gpu: native(device 引数)
examples: [diff_features, morphology_3d]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# morph_tophat3d — 3D `morphology` op

- **データ種**: `voxel` → `voxel`
- **呼び出し**: `import fullseye as fs; fs.ledger.morph_tophat3d(vol, r=1, device='cpu', se='cube')` (実装を直接呼ぶなら `import match3d; match3d.morph_tophat3d(vol, r=1, device='cpu', se='cube')`、台帳から引くなら `ops3d.get("morph_tophat3d")`)
- **GPU**: op 自身の `device=` 引数(native、実測 13.709 倍)。`fullseye.apply` / `run_pipeline` からはまだ GPU に送らない —— 実装を直接 `device="cuda"` で呼ぶ

## 使い方

3D white top-hat = vol − opening。SE より小さい **明構造**を抽出(keypoint 前処理)。

``vol(float32) − morph_open3d(vol, r, ...)``。値は 0 以上で、SE(一辺 ``2r+1`` の cube か
半径 r の ball)に入り切らない明るい突起・粒・細線だけがその高さで残り、それより大きな
明領域と滑らかな背景は 0 になる。背景の緩い明るさムラも除けるので、閾値化の前処理に。
``r`` は「残したい構造の半径」より大きく取る。``se`` は "cube"/"ball"(他は ValueError)、
``device`` は cube+torch のときだけ有効。返り値 ``(D,H,W)`` float32 numpy。
暗い構造を取るなら ``morph_blackhat3d``。

空の入力(``vol`` が 0 要素)は ValueError。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [diff_features](../../../../examples_3d/diff_features.py) — `py -3.11 examples_3d/diff_features.py`
- [morphology_3d](../../../../examples_3d/morphology_3d.py) — `py -3.11 examples_3d/morphology_3d.py`

## 型が繋がる次の op(`voxel` を入力に取れる)

[voxel_to_mips](../transform/voxel_to_mips.md) · [voxel_to_mesh](../transform/voxel_to_mesh.md) · [signed_distance_field](../transform/signed_distance_field.md) · [to_points](../transform/to_points.md) · [sobel3d](../feature/sobel3d.md) · [hessian3d](../feature/hessian3d.md) · [curvature_maps](../feature/curvature_maps.md) · [edt_jfa](../feature/edt_jfa.md)

## 同カテゴリ(`morphology`)

[morph_dilate3d](morph_dilate3d.md) · [morph_erode3d](morph_erode3d.md) · [morph_open3d](morph_open3d.md) · [morph_close3d](morph_close3d.md) · [morph_gradient3d](morph_gradient3d.md) · [morph_blackhat3d](morph_blackhat3d.md)

---
*Provenance: match3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
