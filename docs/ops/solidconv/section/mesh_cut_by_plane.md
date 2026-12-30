---
op: mesh_cut_by_plane
dim: solidconv
category: section
in: mesh × table
out: table
gpu: なし
examples: [section_dimensions]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# mesh_cut_by_plane — SOLIDCONV `section` op

- **データ種**: `mesh × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.mesh_cut_by_plane(mesh, frame, *, side='above') -> 'dict'` (実装を直接呼ぶなら `import solidconv; solidconv.mesh_cut_by_plane(mesh, frame, *, side='above') -> 'dict'`、台帳から引くなら `opssolidconv.get("mesh_cut_by_plane")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

メッシュを好きな平面で切り、閉じた輪(穴つきの多角形)と、閉じない線を分けて返す。

``frame``: 平面の系(:func:`planeconv.plane_frame`)。``side``: 平面に**ちょうど載る**頂点・辺・面の決まり。``"above"``
(既定)は、平面から法線の側へ限りなく小さく動いた所の断面、``"below"`` は反対側。だから、平面に載った箱の底の面は
``"above"`` で輪郭になり、上の面は何も出ない(``"below"`` では逆)。平面に触れるだけの頂点や辺も出ない。
ずらす計算はしない: 頂点の高さが 0 かどうかだけで決めるので、点は平面の上のまま。

返り値: ``rings``・``hole``・``parent``・``area``・``n_parts``(:mod:`planeconv` の多角形と同じ形で、そのまま領域や押し出しに
渡せる)・``face``(輪ごとに、各点から次の点までの線を作った三角形の番号。色や番号を運ぶのに使う)・``lines``(閉じない線
(N,2) の list)・``line_face``・``frame``・``inside_out``(面が内向きだったので輪の向きを直した時 True)・``reason``(閉じない線が
ある、内向き、何も切れない、の説明。普通は空)。

場所が同じ頂点は 1 つとみなす(ばらばらの三角形のファイルでもつながる)。わずかに離れた頂点はつなげず、``lines`` に出る
(先に ``weld_vertices`` で溶接する)。
立体どうしが重なっているメッシュでは輪も重なり、``area`` は重なりを 2 度数える。平面 z = 一定を積み重ねる用途は
``mesh_slice_stack``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [section_dimensions](../../../../examples/section_dimensions.py) — `py -3.11 examples/section_dimensions.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mesh_extrude_polygon](../solid/mesh_extrude_polygon.md) · [mesh_revolve_polygon](../solid/mesh_revolve_polygon.md) · [mesh_from_shape](../solid/mesh_from_shape.md) · [mesh_shadow_region](mesh_shadow_region.md) · [section_wall_thickness](section_wall_thickness.md) · [section_holes](section_holes.md) · [bent_sheet](bent_sheet.md)

## 同カテゴリ(`section`)

[mesh_shadow_region](mesh_shadow_region.md) · [section_wall_thickness](section_wall_thickness.md) · [section_holes](section_holes.md) · [bent_sheet](bent_sheet.md)

---
*Provenance: solidconv.py — SOLIDCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
