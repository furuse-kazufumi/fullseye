---
op: plane_points_to_polygon
dim: planeconv
category: outline
in: matrix
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# plane_points_to_polygon — PLANECONV `outline` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.plane_points_to_polygon(xy, gap=None) -> 'dict'` (実装を直接呼ぶなら `import planeconv; planeconv.plane_points_to_polygon(xy, gap=None) -> 'dict'`、台帳から引くなら `opsplaneconv.get("plane_points_to_polygon")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平面の上の点の集まりを、へこみと穴も追う多角形で囲む。

``xy`` (N,2)(:func:`plane_points_to_xy` の値)。``gap``: 点の無い所のうち、**この直径の円が入る所は外か穴**、入らない所は
点のすき間とみなす(アルファ形状。円の直径で言う)。None なら点の間隔から決め、使った値を返す: 並んだ点なら間隔の 2.4 倍、
ばらばらの点なら偶然の空きより大きい値。それより細いへこみや穴は埋まるので、大事な形があれば ``gap`` を自分で決める。

返り値: ``rings``・``hole``(穴の印)・``parent``(穴を囲む外の輪の番号、外の輪は -1)・``index``(輪ごとの、元の点の番号)・
``area``(穴を引いた面積)・``gap``・``n_parts``・``unused``(どの輪の中にも入らなかった点の番号: 離れた点。同じ場所の点も全部)。

多角形は点そのものを通るので、点が縁まで並んでいても面積は小さめになる。間隔 h の格子では、縁の長さ × 約 h/2 だけ小さく、間隔を
半分にすると不足も約半分になる(:func:`plane_polygon_to_region` の画素の丸めとは別)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[plane_points_to_xy](../frame/plane_points_to_xy.md) · [plane_xy_to_points](../frame/plane_xy_to_points.md) · [plane_polygon_to_region](plane_polygon_to_region.md) · [plane_polygon_to_points](plane_polygon_to_points.md)

## 同カテゴリ(`outline`)

[plane_polygon_to_region](plane_polygon_to_region.md) · [plane_region_to_polygon](plane_region_to_polygon.md) · [plane_polygon_to_points](plane_polygon_to_points.md)

---
*Provenance: planeconv.py — PLANECONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
