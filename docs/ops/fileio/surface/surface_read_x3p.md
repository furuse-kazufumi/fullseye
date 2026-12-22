---
op: surface_read_x3p
dim: fileio
category: surface
in: any
out: any
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# surface_read_x3p — FILEIO `surface` op

- **データ種**: `any` → `any`
- **呼び出し**: `import fullseye as fs; fs.ledger.surface_read_x3p(data)` (実装を直接呼ぶなら `import fileio; fileio.surface_read_x3p(data)`、台帳から引くなら `opsfileio.get("surface_read_x3p")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

X3P の ``bytes`` を高さ場に読み戻す: ``(z, meta)``。``z`` はメートル、``meta`` は ``dx``・``dy``・
``x_offset``・``y_offset``(メートル)・``unit`` = ``"m"``・``feature_type``・``record2``(あれば dict)。

読むのは等間隔の x・y を持つ行列(``SUR``、または ``PRF`` で SizeY = 1)の z だけ(点の並び ``DataList`` と
絶対座標の x・y は ValueError)。z の型は ``I`` / ``L`` / ``F`` / ``D``(整数は CZ の Increment を掛けて Offset を
足す)。``md5checksum.hex`` と ``MD5ChecksumPointData`` を確かめ、合わなければ ValueError。``bindata/valid.bin``
(1 = 有効のビット列)があれば、無効の点を NaN にする。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`any` を入力に取れる)

[table_write_csv](../table/table_write_csv.md) · [table_read_csv](../table/table_read_csv.md) · [mesh_write_ply](../mesh/mesh_write_ply.md) · [mesh_read_ply](../mesh/mesh_read_ply.md) · [mesh_write_stl](../mesh/mesh_write_stl.md) · [mesh_read_stl](../mesh/mesh_read_stl.md) · [mesh_write_obj](../mesh/mesh_write_obj.md) · [mesh_read_obj](../mesh/mesh_read_obj.md)

## 同カテゴリ(`surface`)

[surface_write_x3p](surface_write_x3p.md) · [surface_write_sdf](surface_write_sdf.md) · [surface_read_sdf](surface_read_sdf.md)

---
*Provenance: fileio.py — FILEIO operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
