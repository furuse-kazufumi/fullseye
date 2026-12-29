---
op: mesh_extrude_polygon
dim: solidconv
category: solid
in: table × scalar
out: mesh
gpu: なし
examples: [section_dimensions]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# mesh_extrude_polygon — SOLIDCONV `solid` op

- **データ種**: `table × scalar` → `mesh`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_extrude_polygon(polygon, height, frame=None, *, base=0.0)` (実装を直接呼ぶなら `import solidconv; solidconv.mesh_extrude_polygon(polygon, height, frame=None, *, base=0.0)`、台帳から引くなら `opssolidconv.get("mesh_extrude_polygon")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

穴つきの多角形に厚みを付けて、閉じたメッシュにする(押し出し)。

``polygon``: :mod:`planeconv` の多角形(dict、(N,2)、輪の list)。印の無い輪は、入れ子の深さで外と穴に分ける。
``height``: 厚み。平面の法線の側へ ``base`` から ``base + height`` まで。負なら反対側へ。``frame``: 平面の系
(:func:`planeconv.plane_frame`)。None なら世界の x-y 平面で、z へ押し出す。
領域からは :func:`planeconv.plane_region_to_polygon` を通す。

返り値 ``(V, F)``: 前半の N 点が底、後半の N 点が上(多角形の点の順。同じ点の繰り返しは 1 つにし、
輪どうしが点で触れ合う時はその点で輪をつなぎ直すので、順が変わる)。面は、底、上、側面の順。閉じていて
(どの辺もちょうど 2 枚)、体積は丸めの範囲で **多角形の面積 × 厚み**。平らな面の三角形は細長い物が混ざる(形は正しい)。
点が多いと遅い: 縁の点が 4 千で 0.4 秒、4 万で 27 秒。
輪が交わる、重なる、``hole`` の印が入れ子と合わない時は ``ValueError``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [section_dimensions](../../../../examples/section_dimensions.py) — `py -3.11 examples/section_dimensions.py`

## 型が繋がる次の op(`mesh` を入力に取れる)

[mesh_cut_by_plane](../section/mesh_cut_by_plane.md) · [mesh_shadow_region](../section/mesh_shadow_region.md)

## 同カテゴリ(`solid`)

[mesh_revolve_polygon](mesh_revolve_polygon.md) · [mesh_from_shape](mesh_from_shape.md)

---
*Provenance: solidconv.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
