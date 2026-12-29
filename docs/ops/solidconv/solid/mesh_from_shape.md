---
op: mesh_from_shape
dim: solidconv
category: solid
in: table
out: mesh
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# mesh_from_shape — SOLIDCONV `solid` op

- **データ種**: `table` → `mesh`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_from_shape(shape, n=64, *, pose=None)` (実装を直接呼ぶなら `import solidconv; solidconv.mesh_from_shape(shape, n=64, *, pose=None)`、台帳から引くなら `opssolidconv.get("mesh_from_shape")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

箱・球・円柱・平面の板を、置いた場所と向きのままメッシュにする。

``shape`` は :func:`camview.view_render` と同じ書き方の dict: ``{"box": {"center", "size", "R"}}`` /
``{"sphere": {"center", "radius"}}`` / ``{"cylinder": {"center", "axis", "radius", "height"}}`` /
``{"plane": {"point", "normal", "size"}}``(``size`` = 1 辺か (x, y)。限りない平面はメッシュにできないので要る)。
``pose``: 物 → 世界の 4x4。``n``: 円の等分の数(球は経線 n 本、緯度は n/2 段)。箱と平面では使わない。

返り値 ``(V, F)``。箱・球・円柱は閉じている。面の順: 箱は 2 枚ずつ -x, +x, -y, +y, -z, +z(``F`` の番号 // 2 が
``view_render`` の ``face_id``)、円柱は側面 2n 枚・軸の先の端 n 枚・反対の端 n 枚。

点は真の面の上にあるので、体積は小さめになる。円柱は ``sin(t) / t`` 倍(t = 2π / n)、n = 64 で −0.16 %。球は n = 64 で
−0.40 %。どちらも、刻みを半分にすると不足は 1/4 になる。箱は丸めだけ。

三角形がほぼ同じ大きさの球は ``geodesic_dome``、ドーナツは ``mesh_torus``。点群は出来たメッシュを ``mesh_to_points`` へ、
ボクセルは ``render3d.voxelize_solid`` か ``box_sdf`` などへ。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`mesh` を入力に取れる)

[mesh_cut_by_plane](../section/mesh_cut_by_plane.md) · [mesh_shadow_region](../section/mesh_shadow_region.md)

## 同カテゴリ(`solid`)

[mesh_extrude_polygon](mesh_extrude_polygon.md) · [mesh_revolve_polygon](mesh_revolve_polygon.md)

---
*Provenance: solidconv.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
