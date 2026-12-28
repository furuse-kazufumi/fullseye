---
op: plane_points_to_xy
dim: planeconv
category: frame
in: table × points
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# plane_points_to_xy — PLANECONV `frame` op

- **データ種**: `table × points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.plane_points_to_xy(frame, points) -> 'dict'` (実装を直接呼ぶなら `import planeconv; planeconv.plane_points_to_xy(frame, points) -> 'dict'`、台帳から引くなら `opsplaneconv.get("plane_points_to_xy")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

3-D の点を平面へまっすぐ下ろし、平面の座標と高さにする。

返り値(入力と同じ並び・同じ数なので、番号や色はそのまま対応する): ``xy`` (N,2)・``height`` (N,)(法線の側が正。
:func:`plane_xy_to_points` に両方渡せば、丸めの範囲で元の点に戻る)。NaN の点は NaN のまま残す。
カメラの視線に沿って写すのではなく、法線に沿って下ろす。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[plane_xy_to_points](plane_xy_to_points.md) · [plane_polygon_to_region](../outline/plane_polygon_to_region.md) · [plane_polygon_to_points](../outline/plane_polygon_to_points.md)

## 同カテゴリ(`frame`)

[plane_frame](plane_frame.md) · [plane_xy_to_points](plane_xy_to_points.md)

---
*Provenance: planeconv.py — PLANECONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
