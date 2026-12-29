---
op: plane_region_to_polygon
dim: planeconv
category: outline
in: mask
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# plane_region_to_polygon — PLANECONV `outline` op

- **データ種**: `mask` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.plane_region_to_polygon(region, grid=None) -> 'dict'` (実装を直接呼ぶなら `import planeconv; planeconv.plane_region_to_polygon(region, grid=None) -> 'dict'`、台帳から引くなら `opsplaneconv.get("plane_region_to_polygon")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

領域の画像を、画素の縁をたどる穴つきの多角形にする(戻すと 1 画素も違わない)。

``region`` (H,W): 0 でない所が中。``grid``: :func:`plane_polygon_to_region` の返り値の ``grid``。None なら 1 画素 = 1、
``x = 列``、``y = -行``。角だけで触れ合う画素は別の塊に分ける(4 近傍)。まっすぐ続く縁の点は省く。

返り値: ``rings``・``hole``・``parent``・``area``(画素数 × 画素の面積と一致)・``n_parts``。縁は階段なので、斜めの縁の
**長さ**は最大 1.41 倍に出て、画素を細かくしても減らない(面積は正しい)。長さが要る時は、
領域を ``gen_contour_region_xld`` → ``smooth_contours_xld``(a = 1)へ通した、なめらかな輪郭で測る(半径 60 画素の円で誤差 0.1 %)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[plane_points_to_xy](../frame/plane_points_to_xy.md) · [plane_xy_to_points](../frame/plane_xy_to_points.md) · [plane_polygon_to_region](plane_polygon_to_region.md) · [plane_polygon_to_points](plane_polygon_to_points.md)

## 同カテゴリ(`outline`)

[plane_points_to_polygon](plane_points_to_polygon.md) · [plane_polygon_to_region](plane_polygon_to_region.md) · [plane_polygon_to_points](plane_polygon_to_points.md)

---
*Provenance: planeconv.py — PLANECONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
