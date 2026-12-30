---
op: ellipse
dim: annotate
category: shape
in: image2d
out: image2d
gpu: なし
examples: [annotate_gallery, light_plan_demo, poc_camera_calibration, poc_compendial_particle_microscopy, poc_dimensional_inspection, poc_driving_crossing, poc_driving_lateral, poc_driving_pass, poc_dual_energy_xray, poc_interferometry_step, poc_machine_condition_fusion, poc_mixed_case_depalletizing, poc_peg_insertion_tactile, poc_polarization_specular, poc_public_camera_heading_real, poc_real_bg_kalman_tracking, poc_real_chessboard_undistort, poc_real_file_formats, poc_real_sem_metal_layer, poc_real_stereo_multiscanline, poc_real_tless_6dof, shape_match_deform_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# ellipse — ANNOTATE `shape` op

- **データ種**: `image2d` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.ellipse(img, center, radii, angle_deg=0.0, color='neutral', width=2, fill=False, alpha=1.0, scheme='okabe_ito')` (実装を直接呼ぶなら `import annotate; annotate.ellipse(img, center, radii, angle_deg=0.0, color='neutral', width=2, fill=False, alpha=1.0, scheme='okabe_ito')`、台帳から引くなら `opsannotate.get("ellipse")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

楕円(``angle_deg`` で回転、``fill=True`` で塗り)。

Raises
------
ValueError
    半径が非正、非有限、alpha が [0,1] の外。

描画: 画素を ``angle_deg`` だけ回した局所座標 ``(u, v)`` に写し、
``q = (u/ra)^2 + (v/rb)^2`` で判定する。``fill=True`` は ``q <= 1``、
``fill=False`` は ``|sqrt(q) - 1| <= max(1, width) / (2 min(ra, rb))`` の帯
(アンチエイリアス無し)。帯の幅を**短軸で正規化**しているので、扁平な楕円では
長軸の端ほど線が太く見える(近似)。

- ``center``: ``(x, y)``、x = 列・y = 行。画像外でもよい。
- ``radii``: ``(ra, rb)`` [px]。``ra`` が ``angle_deg`` 方向、``rb`` がその直交方向。
  両方とも正。
- ``angle_deg``: 回転角 [度]。x 軸から時計回り(画面座標、y が下向き)。
- ``width``: 線幅 [px] (``fill=False`` のとき)。
- ``img`` / ``color`` / ``alpha`` / ``scheme`` の扱いは ``rounded_rect`` と同じ
  (float64 複製、``[0, 1]``、役割名か RGB)。
- 返り値: 入力と同形の float64。

``ra == rb`` なら円。計測結果(楕円フィットの ``row, col, phi, ra, rb``)を
重ねるときは ``center=(col, row)``、``angle_deg=degrees(phi)`` に読み替える。

## 詳しい使い方ガイド

- [figure_annotation ファミリ ガイド](../guides/figure_annotation.md)

## 背景知識ガイド(この op の手前にある物理・規約)

- [dataset_conventions](../guides/dataset_conventions.md) — 学習データセット規約の知識 — COCO / YOLO / VOC と外観検査での落とし穴

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [annotate_gallery](../../../../examples/annotate_gallery.py) — `py -3.11 examples/annotate_gallery.py`
- [light_plan_demo](../../../../examples/light_plan_demo.py) — `py -3.11 examples/light_plan_demo.py`
- [poc_camera_calibration](../../../../examples/poc_camera_calibration.py) — `py -3.11 examples/poc_camera_calibration.py`
- [poc_compendial_particle_microscopy](../../../../examples/poc_compendial_particle_microscopy.py) — `py -3.11 examples/poc_compendial_particle_microscopy.py`
- [poc_dimensional_inspection](../../../../examples/poc_dimensional_inspection.py) — `py -3.11 examples/poc_dimensional_inspection.py`
- [poc_driving_crossing](../../../../examples/poc_driving_crossing.py) — `py -3.11 examples/poc_driving_crossing.py`
- [poc_driving_lateral](../../../../examples/poc_driving_lateral.py) — `py -3.11 examples/poc_driving_lateral.py`
- [poc_driving_pass](../../../../examples/poc_driving_pass.py) — `py -3.11 examples/poc_driving_pass.py`
- [poc_dual_energy_xray](../../../../examples/poc_dual_energy_xray.py) — `py -3.11 examples/poc_dual_energy_xray.py`
- [poc_interferometry_step](../../../../examples/poc_interferometry_step.py) — `py -3.11 examples/poc_interferometry_step.py`
- [poc_machine_condition_fusion](../../../../examples/poc_machine_condition_fusion.py) — `py -3.11 examples/poc_machine_condition_fusion.py`
- [poc_mixed_case_depalletizing](../../../../examples/poc_mixed_case_depalletizing.py) — `py -3.11 examples/poc_mixed_case_depalletizing.py`
- [poc_peg_insertion_tactile](../../../../examples/poc_peg_insertion_tactile.py) — `py -3.11 examples/poc_peg_insertion_tactile.py`
- [poc_polarization_specular](../../../../examples/poc_polarization_specular.py) — `py -3.11 examples/poc_polarization_specular.py`
- [poc_public_camera_heading_real](../../../../examples/poc_public_camera_heading_real.py) — `py -3.11 examples/poc_public_camera_heading_real.py`
- [poc_real_bg_kalman_tracking](../../../../examples/poc_real_bg_kalman_tracking.py) — `py -3.11 examples/poc_real_bg_kalman_tracking.py`
- [poc_real_chessboard_undistort](../../../../examples/poc_real_chessboard_undistort.py) — `py -3.11 examples/poc_real_chessboard_undistort.py`
- [poc_real_file_formats](../../../../examples/poc_real_file_formats.py) — `py -3.11 examples/poc_real_file_formats.py`
- [poc_real_sem_metal_layer](../../../../examples/poc_real_sem_metal_layer.py) — `py -3.11 examples/poc_real_sem_metal_layer.py`
- [poc_real_stereo_multiscanline](../../../../examples/poc_real_stereo_multiscanline.py) — `py -3.11 examples/poc_real_stereo_multiscanline.py`
- [poc_real_tless_6dof](../../../../examples/poc_real_tless_6dof.py) — `py -3.11 examples/poc_real_tless_6dof.py`
- [shape_match_deform_inspect](../../../../examples/shape_match_deform_inspect.py) — `py -3.11 examples/shape_match_deform_inspect.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[text_box](../text/text_box.md) · [arrow](../pointer/arrow.md) · [leader_line](../pointer/leader_line.md) · [label_points](../pointer/label_points.md) · [crosshair](../pointer/crosshair.md) · [legend_box](../furniture/legend_box.md) · [color_bar](../furniture/color_bar.md) · [scale_bar](../furniture/scale_bar.md)

## 同カテゴリ(`shape`)

[rounded_rect](rounded_rect.md) · [filled_polygon](filled_polygon.md) · [arc](arc.md)

---
*Provenance: annotate.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
