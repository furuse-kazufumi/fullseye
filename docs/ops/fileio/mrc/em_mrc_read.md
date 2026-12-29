---
op: em_mrc_read
dim: fileio
category: mrc
in: any
out: any
gpu: なし
examples: [fileio_scientific_roundtrip, poc_real_file_formats]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# em_mrc_read — FILEIO `mrc` op

- **データ種**: `any` → `any`
- **呼び出し**: `import fullseye as fs; fs.ledger.em_mrc_read(data)` (実装を直接呼ぶなら `import fileio; fileio.em_mrc_read(data)`、台帳から引くなら `opsfileio.get("em_mrc_read")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

MRC2014/CCP4 の mode 0/1/2/6 を ``(image_or_volume, meta)`` として読む。

``meta`` は Å 単位を明示した ``voxel_size`` / ``origin`` を返す。非標準軸順、
extended header、切れたデータ、shape と mode の不一致は名指しで拒否する。
``nstart`` は最初のボクセルの単位胞内の格子番号 (x, y, z)(NXSTART/NYSTART/NZSTART、
``origin`` には足していない)、``cell_angles`` は軸の間の角度 (alpha, beta, gamma) [度]。
直角でない格子は読めるが、``voxel_size`` だけで位置を計算すると誤るので ``UserWarning`` を出す
(角度が 3 つとも 0 = 未記入のファイルには出さない)。
呼び出し例: ``volume, meta = em_mrc_read(payload)``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [fileio_scientific_roundtrip](../../../../examples/fileio_scientific_roundtrip.py) — `py -3.11 examples/fileio_scientific_roundtrip.py`
- [poc_real_file_formats](../../../../examples/poc_real_file_formats.py) — `py -3.11 examples/poc_real_file_formats.py`

## 型が繋がる次の op(`any` を入力に取れる)

[table_write_csv](../table/table_write_csv.md) · [table_read_csv](../table/table_read_csv.md) · [mesh_write_ply](../mesh/mesh_write_ply.md) · [mesh_read_ply](../mesh/mesh_read_ply.md) · [mesh_write_stl](../mesh/mesh_write_stl.md) · [mesh_read_stl](../mesh/mesh_read_stl.md) · [mesh_write_obj](../mesh/mesh_write_obj.md) · [mesh_read_obj](../mesh/mesh_read_obj.md)

## 同カテゴリ(`mrc`)

[em_mrc_write](em_mrc_write.md)

---
*Provenance: fileio.py — FILEIO operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
