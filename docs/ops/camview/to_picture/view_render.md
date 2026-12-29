---
op: view_render
dim: camview
category: to_picture
in: camera × mesh
out: table
gpu: なし
examples: [camera_click_to_grasp]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# view_render — CAMVIEW `to_picture` op

- **データ種**: `camera × mesh` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_render(cam, objects, *, light=None, ambient=0.35, background=(0.0, 0.0, 0.0)) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_render(cam, objects, *, light=None, ambient=0.35, background=(0.0, 0.0, 0.0)) -> 'dict'`、台帳から引くなら `opscamview.get("view_render")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

物の並びをカメラで見て、色・深さ・番号・法線・3-D 座標を同じ画素の並びで返す。

``objects`` は dict の list。1 つの dict に次のどれか 1 つ: ``"mesh": (V, F)``(``color`` 1 色か面ごと、``vertex_color``)/
``"points": (N,3)``(``color``、``normals``、``radius_px`` = 1.5)/ ``"gs"``: 3DGS の dict(:func:`gsplatnp.gs_from_world`)/
``"box": {center, size, R}`` / ``"sphere": {center, radius}`` / ``"cylinder": {center, axis, radius, height}`` /
``"plane": {point, normal}``(限りない平面)。どれにも ``"id"``(1 以上の整数、画像の中の番号)・``"name"``・
``"pose"``(物 → 世界の 4x4)を付けられる。番号を付けなければ並びの順に 1, 2, 3, ...。渡した番号は振り直さない。

返り値(どれも (H, W) か (H, W, 3)): ``color``・``depth``(光軸の向きの距離、何も無い所は ``inf``)・``object_id``(何も無い所は 0。
そのままラベル画像として使える)・``face_id``(その物の中の三角形の番号。箱は 0..5 = -x, +x, -y, +y, -z, +z、
円柱は 0 側面・1, 2 端、点と 3DGS は -1)・``point_id``(点の組の中の点の番号、他は -1)・``normal``(世界の系、カメラの側を向く、
分からない所は NaN)・``xyz``(世界の座標、何も無い所は NaN)。ほかに ``objects``(番号・種類・名前・写った画素数)、
``lost``(運べなかった物の説明)、``camera``。

``light``: None なら色そのまま。``"camera"``(カメラの側から照らす)か、光の来る向き (3,)(**世界の系**)を渡すと、明るさ
``ambient + (1 - ambient) |n・l|`` を掛ける。3DGS の色には掛けない。

三角形は :func:`render3d.render_mesh` で描く(ゆがみ・skew のあるカメラと、カメラの面をまたぐ三角形は、画素ごとの視線との
交点で解く)。基本の形は式で解くので、縁も滑らか。点は半径 ``radius_px`` の円(中心が円の中にある画素を塗る。0.7 より小さい
半径では 1 画素も塗らない点がある。0 は特別で、どの点もそれが入る 1 画素を塗る)で、深さは点の深さ。3DGS は
:func:`gsplatnp.gs_render`(不透明度 0.5 以上の画素だけ)で、ゆがみのあるカメラでは断る。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [camera_click_to_grasp](../../../../examples/camera_click_to_grasp.py) — `py -3.11 examples/camera_click_to_grasp.py`

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_picture`)

[view_points_to_pixels](view_points_to_pixels.md) · [view_visible_points](view_visible_points.md) · [view_visible_share](view_visible_share.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
