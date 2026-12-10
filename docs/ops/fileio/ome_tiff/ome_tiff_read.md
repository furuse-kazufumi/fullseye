---
op: ome_tiff_read
dim: fileio
category: ome_tiff
in: any
out: any
gpu: なし
examples: [fileio_scientific_roundtrip, poc_real_file_formats]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# ome_tiff_read — FILEIO `ome_tiff` op

- **データ種**: `any` → `any`
- **呼び出し**: `import fullseye as fs; fs.ledger.ome_tiff_read(data)` (実装を直接呼ぶなら `import fileio; fileio.ome_tiff_read(data)`、台帳から引くなら `opsfileio.get("ome_tiff_read")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

OME-TIFF を ``(stack, meta)`` として読み、OME-XML と配列を相互検証する。

``meta`` は TCZYX 部分列の ``axes``、物理サイズと単位、チャネル名を持つ。:func:`ome_tiff_write`
の書いた長さ 1 の軸は記録から戻す(他の書き手のファイルでは tifffile と同じく長さ 1 の軸を畳む)。
通常 TIFF、複数 Image、XML の Size/dtype と TIFF の不一致、無名チャネルは拒否する。
呼び出し例: ``stack, meta = ome_tiff_read(payload)``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [fileio_scientific_roundtrip](../../../../examples/fileio_scientific_roundtrip.py) — `py -3.11 examples/fileio_scientific_roundtrip.py`
- [poc_real_file_formats](../../../../examples/poc_real_file_formats.py) — `py -3.11 examples/poc_real_file_formats.py`

## 型が繋がる次の op(`any` を入力に取れる)

[table_write_csv](../table/table_write_csv.md) · [table_read_csv](../table/table_read_csv.md) · [mesh_write_ply](../mesh/mesh_write_ply.md) · [mesh_read_ply](../mesh/mesh_read_ply.md) · [mesh_write_stl](../mesh/mesh_write_stl.md) · [mesh_read_stl](../mesh/mesh_read_stl.md) · [mesh_write_obj](../mesh/mesh_write_obj.md) · [mesh_read_obj](../mesh/mesh_read_obj.md)

## 同カテゴリ(`ome_tiff`)

[ome_tiff_write](ome_tiff_write.md)

---
*Provenance: fileio.py — FILEIO operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
