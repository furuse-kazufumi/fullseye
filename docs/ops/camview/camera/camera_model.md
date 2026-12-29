---
op: camera_model
dim: camview
category: camera
in: matrix
out: camera
gpu: なし
examples: [camera_click_to_grasp]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# camera_model — CAMVIEW `camera` op

- **データ種**: `matrix` → `camera`
- **呼び出し**: `import fullseye as fs; fs.ledger.camera_model(K, size, pose=None, *, axes=None, direction=None, dist=None, pixel_center='integer', unit=None)` (実装を直接呼ぶなら `import camview; camview.camera_model(K, size, pose=None, *, axes=None, direction=None, dist=None, pixel_center='integer', unit=None)`、台帳から引くなら `opscamview.get("camera_model")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

カメラ 1 個を、内部行列・画像の大きさ・姿勢とその決まり・レンズのゆがみから作る。

``K`` (3,3) [画素]、``size = (width, height)``、``pose`` = 4x4・3x4・``(R, t)``。姿勢を渡す時は ``axes``
(``"opencv"`` / ``"opengl"`` / ``"ros"``)と ``direction``(``"world_to_camera"`` / ``"camera_to_world"``)を必ず言う。
言わない姿勢は推測せず断る。``pose=None`` はカメラの系 = 世界(OpenCV の軸: x 右・y 下・z 前)。
``dist = [k1, k2, p1, p2(, k3)]``(OpenCV の順、:func:`camera.distort_points` と同じ式)。
``pixel_center="half"``: 画素の中心を ``c + 0.5`` と数える K(COLMAP・OpenGL の流儀)。cx, cy から 0.5 を引いて持つ。
``unit``: 世界の長さの単位の名前(``"m"``, ``"mm"``)。計算には使わず、答えに載せる。

返り値は :class:`CameraModel`。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [camera_click_to_grasp](../../../../examples/camera_click_to_grasp.py) — `py -3.11 examples/camera_click_to_grasp.py`

## 型が繋がる次の op(`camera` を入力に取れる)

[view_points_to_pixels](../to_picture/view_points_to_pixels.md) · [view_render](../to_picture/view_render.md) · [view_visible_points](../to_picture/view_visible_points.md) · [view_visible_share](../to_picture/view_visible_share.md) · [view_pixels_to_rays](../to_space/view_pixels_to_rays.md) · [view_pixels_to_points](../to_space/view_pixels_to_points.md) · [view_ray_hits](../to_space/view_ray_hits.md) · [view_region_to_points](../to_space/view_region_to_points.md)

## 同カテゴリ(`camera`)

[camera_pose_convert](camera_pose_convert.md) · [camera_convention_find](camera_convention_find.md) · [camera_conventions](camera_conventions.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
