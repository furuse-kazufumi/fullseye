---
op: surface_write_x3p
dim: fileio
category: surface
in: depth
out: any
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# surface_write_x3p — FILEIO `surface` op

- **データ種**: `depth` → `any`
- **呼び出し**: `import fullseye as fs; fs.ledger.surface_write_x3p(z, *, meta)` (実装を直接呼ぶなら `import fileio; fileio.surface_write_x3p(z, *, meta)`、台帳から引くなら `opsfileio.get("surface_write_x3p")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

高さ場を X3P(ISO 25178-72、ISO 5436-2 の XML を zip に入れた容器)の ``bytes`` にする。

``z[i, j]`` は i = 行 = y、j = 列 = x の高さ。``meta`` は ``dx``(x の標本間隔)と ``unit``(``m`` / ``mm`` / ``um``
/ ``nm``、高さと間隔の共通の単位)が必須で、``dy``(既定 ``dx``)・``x_offset``・``y_offset`` と ``record2`` を
任意に持つ。ファイルには規格どおり**メートル**で書く(x と y は等間隔の軸 ``I``、z は値の軸 ``A`` で 64 bit 浮動小数
``D``、リトルエンディアン、x が最も速く回る)。``NaN`` の点は無効点として NaN のまま書く。
``record2``(計測の記録)は ``date``・``manufacturer``・``model``・``serial``・``version``・``calibration_date``・
``probing``(``Contacting`` / ``NonContacting`` / ``Software``)が必須、``creator``・``probing_id``・``comment`` が
任意。省くと Record2 を書かない(規格で任意)。zip の中は ``main.xml``・``bindata/data.bin``・``md5checksum.hex``
(``main.xml`` の MD5)で、``main.xml`` は ``data.bin`` の MD5 を持つ。日付を入れない限り同じ入力から同じ bytes。
呼び出し例: ``surface_write_x3p(z, meta={"dx": 0.5, "unit": "um"})``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`any` を入力に取れる)

[table_write_csv](../table/table_write_csv.md) · [table_read_csv](../table/table_read_csv.md) · [mesh_write_ply](../mesh/mesh_write_ply.md) · [mesh_read_ply](../mesh/mesh_read_ply.md) · [mesh_write_stl](../mesh/mesh_write_stl.md) · [mesh_read_stl](../mesh/mesh_read_stl.md) · [mesh_write_obj](../mesh/mesh_write_obj.md) · [mesh_read_obj](../mesh/mesh_read_obj.md)

## 同カテゴリ(`surface`)

[surface_read_x3p](surface_read_x3p.md) · [surface_write_sdf](surface_write_sdf.md) · [surface_read_sdf](surface_read_sdf.md)

---
*Provenance: fileio.py — FILEIO operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
