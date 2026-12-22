---
op: surface_read_sdf
dim: fileio
category: surface
in: text
out: any
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# surface_read_sdf — FILEIO `surface` op

- **データ種**: `text` → `any`
- **呼び出し**: `import fullseye as fs; fs.ledger.surface_read_sdf(text)` (実装を直接呼ぶなら `import fileio; fileio.surface_read_sdf(text)`、台帳から引くなら `opsfileio.get("surface_read_sdf")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

SDF の ASCII(``aBCR-1.0`` / ``aISO-1.0``)を高さ場に読み戻す: ``(z, meta)``。``z`` はメートル
(値 × Zscale)、``meta`` は ``dx``・``dy``(Xscale・Yscale)・``unit`` = ``"m"``・``manufacturer``。
値の数が NumPoints × NumProfiles と合わなければ ValueError。バイナリの SDF(``b`` で始まる)は読まない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`any` を入力に取れる)

[table_write_csv](../table/table_write_csv.md) · [table_read_csv](../table/table_read_csv.md) · [mesh_write_ply](../mesh/mesh_write_ply.md) · [mesh_read_ply](../mesh/mesh_read_ply.md) · [mesh_write_stl](../mesh/mesh_write_stl.md) · [mesh_read_stl](../mesh/mesh_read_stl.md) · [mesh_write_obj](../mesh/mesh_write_obj.md) · [mesh_read_obj](../mesh/mesh_read_obj.md)

## 同カテゴリ(`surface`)

[surface_write_x3p](surface_write_x3p.md) · [surface_read_x3p](surface_read_x3p.md) · [surface_write_sdf](surface_write_sdf.md)

---
*Provenance: fileio.py — FILEIO operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
