---
op: plane_polygon_to_points
dim: planeconv
category: outline
in: table × table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# plane_polygon_to_points — PLANECONV `outline` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.plane_polygon_to_points(frame, polygon, step=None, *, fill=False) -> 'dict'` (実装を直接呼ぶなら `import planeconv; planeconv.plane_polygon_to_points(frame, polygon, step=None, *, fill=False) -> 'dict'`、台帳から引くなら `opsplaneconv.get("plane_polygon_to_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平面の上の多角形を、3-D の輪郭と点群へ戻す。

``step`` [平面の単位]: 辺をこの間隔より細かく刻む(角の点はそのまま残す)。None なら角の点だけ。``fill=True``(``step`` が要る)
なら、中も ``step`` の格子で埋める。

返り値: ``contours``(輪ごとの (N,3)、輪の順と向きは入力のまま)・``points`` (M,3)(全部の輪の点、続けて中の点)・``ring``
(M,)(その点の輪の番号、中の点は -1)・``normal`` (3,)(平面の法線)。平面からの高さは 0(点群から来た時の凹凸は失われている)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[plane_points_to_xy](../frame/plane_points_to_xy.md) · [plane_xy_to_points](../frame/plane_xy_to_points.md) · [plane_polygon_to_region](plane_polygon_to_region.md)

## 同カテゴリ(`outline`)

[plane_points_to_polygon](plane_points_to_polygon.md) · [plane_polygon_to_region](plane_polygon_to_region.md) · [plane_region_to_polygon](plane_region_to_polygon.md)

---
*Provenance: planeconv.py — PLANECONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
