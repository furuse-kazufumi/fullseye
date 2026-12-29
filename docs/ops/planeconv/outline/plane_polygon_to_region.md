---
op: plane_polygon_to_region
dim: planeconv
category: outline
in: table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# plane_polygon_to_region — PLANECONV `outline` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.plane_polygon_to_region(polygon, cell=None, *, grid=None) -> 'dict'` (実装を直接呼ぶなら `import planeconv; planeconv.plane_polygon_to_region(polygon, cell=None, *, grid=None) -> 'dict'`、台帳から引くなら `opsplaneconv.get("plane_polygon_to_region")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平面の多角形(穴つき)を、領域の画像にする。

``cell``: 1 画素の大きさ [平面の単位]。画像の範囲は多角形に 1 画素の余白を付けて決め、左と上の端を画素の境に合わせる。決まった画像に合わせる時は ``grid`` を
渡す(``{"x0", "y0", "cell", "shape"}``、モジュールの説明を参照)。画素の**中心**が中にある画素を採る。縁の上にちょうど乗る
中心は片側だけ採るので、辺を分け合う 2 つの多角形が同じ画素を取り合う事も、すき間が空く事も無い。

返り値: ``region`` (H,W) bool・``grid``・``area``(画素数 × 画素の面積)・``n_outside_rings``(画像の外へはみ出した輪の数)。
面積のずれは、おおよそ縁の画素の数の平方根に比例し、画素を半分にすると平均で 1/3 ほどになる(まっすぐな縁が画素の列と
そろう形では 1/2)。1 画素より細い所は消える事がある。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[plane_points_to_xy](../frame/plane_points_to_xy.md) · [plane_xy_to_points](../frame/plane_xy_to_points.md) · [plane_polygon_to_points](plane_polygon_to_points.md)

## 同カテゴリ(`outline`)

[plane_points_to_polygon](plane_points_to_polygon.md) · [plane_region_to_polygon](plane_region_to_polygon.md) · [plane_polygon_to_points](plane_polygon_to_points.md)

---
*Provenance: planeconv.py — PLANECONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
