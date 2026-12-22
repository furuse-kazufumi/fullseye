---
op: surface_write_sdf
dim: fileio
category: surface
in: depth
out: text
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# surface_write_sdf — FILEIO `surface` op

- **データ種**: `depth` → `text`
- **呼び出し**: `import fullseye as fs; fs.ledger.surface_write_sdf(z, *, meta)` (実装を直接呼ぶなら `import fileio; fileio.surface_write_sdf(z, *, meta)`、台帳から引くなら `opsfileio.get("surface_write_sdf")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

高さ場を SDF(ISO 25178-71 の ASCII、元は欧州の BCR 報告の Surface Data File)の文字列にする。

見出しは ``aBCR-1.0`` と ``ManufacID``・``CreateDate``・``ModDate``(``DDMMYYYYHHMM``)・``NumPoints``(1 断面の点
の数 = 列の数)・``NumProfiles``(断面の数 = 行の数)・``Xscale``・``Yscale``(標本間隔 [m])・``Zscale``
(高さ = 値 × Zscale)・``Zresolution``・``Compression``・``DataType``(7 = 64 bit 浮動小数)・``CheckType``、
``*`` の行のあとに断面ごとの値を 1 行 1 つ、最後に ``*``。高さはメートルの値をそのまま書き、Zscale = 1。
``meta`` は ``dx``・``unit`` が必須、``dy``・``manufacturer``(10 字までの ASCII、既定 ``fullseye``)・
``date``(datetime、既定は 1970-01-01 00:00 で、同じ入力から同じ文字列)を任意に持つ。SDF には無効点の印が
無いので、``NaN`` があれば ValueError(X3P なら書ける)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`text` を入力に取れる)

[table_read_csv](../table/table_read_csv.md) · [mesh_read_ply](../mesh/mesh_read_ply.md) · [mesh_read_stl](../mesh/mesh_read_stl.md) · [mesh_read_obj](../mesh/mesh_read_obj.md) · [mesh_read_off](../mesh/mesh_read_off.md) · [points_read_xyz](../points/points_read_xyz.md) · [e57_read](../e57/e57_read.md) · [archive_probe](../archive/archive_probe.md)

## 同カテゴリ(`surface`)

[surface_write_x3p](surface_write_x3p.md) · [surface_read_x3p](surface_read_x3p.md) · [surface_read_sdf](surface_read_sdf.md)

---
*Provenance: fileio.py — FILEIO operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
