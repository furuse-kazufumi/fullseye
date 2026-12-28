---
op: plane_xy_to_points
dim: planeconv
category: frame
in: table × matrix
out: points
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# plane_xy_to_points — PLANECONV `frame` op

- **データ種**: `table × matrix` → `points`
- **呼び出し**: `import fullseye as fs; fs.ledger.plane_xy_to_points(frame, xy, height=0.0) -> 'np.ndarray'` (実装を直接呼ぶなら `import planeconv; planeconv.plane_xy_to_points(frame, xy, height=0.0) -> 'np.ndarray'`、台帳から引くなら `opsplaneconv.get("plane_xy_to_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平面の座標 (N,2) と高さから、3-D の点 (N,3) へ戻す。

``height``: 平面からの高さ(1 つか N 個、法線の側が正)。0 なら平面の上の点。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`points` を入力に取れる)

[plane_frame](plane_frame.md) · [plane_points_to_xy](plane_points_to_xy.md)

## 同カテゴリ(`frame`)

[plane_frame](plane_frame.md) · [plane_points_to_xy](plane_points_to_xy.md)

---
*Provenance: planeconv.py — PLANECONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
