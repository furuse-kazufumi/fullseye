---
op: data_to_pixel
dim: annotate
category: plot
in: axes × signal × signal
out: pairs
gpu: 鎖の中だけ(許可リスト)
examples: [annotate_gallery, poc_beam_modal_video, poc_camera_calibration, poc_crack_width_timeseries, poc_moire_alignment, poc_motion_magnification, poc_real_sem_metal_layer, poc_real_tless_6dof, poc_strain_history, poc_structure_4d_deterioration, poc_superresolution_limits, poc_traffic_counting, poc_vial_particle_pod, poc_wound_area_tracking, poc_xyt_event_surface]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# data_to_pixel — ANNOTATE `plot` op

- **データ種**: `axes × signal × signal` → `pairs`
- **呼び出し**: `import fullseye as fs; fs.ledger.data_to_pixel(axes, x, y)` (実装を直接呼ぶなら `import annotate; annotate.data_to_pixel(axes, x, y)`、台帳から引くなら `opsannotate.get("data_to_pixel")`)
- **台帳経由の戻り値**: `fullseye.ledger.data_to_pixel(...)` は**宣言 out 型 `pairs` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が要るときは `fullseye.ledger.data_to_pixel.raw(...)`、または `annotate.data_to_pixel` を直接呼ぶ。
- **GPU**: 鎖の中だけ(許可リストの機械的 GPU 経路、CuPy)。隣の段も許可リストのときだけGPU に載せたまま走る。単独の呼び出しは CPU

## 使い方

:func:`axes_transform` の対応でデータ点を画素 (x,y) に写す。

**クリップしない** ―― ``np.clip(v, lo, hi)`` は ``lo > hi``(反転軸)の
とき黙って ``hi`` を返し、全点が端に貼り付いた「もっともらしい嘘の図」に
なる(この repo の生成器で実際に一度騙されている)。範囲外を弾くのは
:func:`plot_series` の ``clip=True`` の仕事で、そこでは**例外**にする。

Returns
-------
(ndarray, ndarray)
    ``px``, ``py``(float、丸めない ―― 丸めは描画側の仕事)。

Raises
------
ValueError
    log 軸に 0 以下の値を渡したとき(-inf を「端」として描く図は嘘になる)。
    ``x`` と ``y`` の長さが違うとき(下記)。

Notes
-----
**長さの不一致を拒否するのは 2026-09-02 に足した**。連鎖ファザーがこの op を
実行できるようになった直後、長さの違う 2 本の signal を渡す経路で採掘器が
``np.stack`` の生の ValueError で落ちて発覚した。それまでは ``x`` 7 点・
``y`` 3 点でも**例外を出さず、長さの違う 2 本をそのまま返していた**。

危ないのは落ちることではなく、落ちないこと ―― 返った 2 本を ``zip`` すると
**3 点だけが、x の先頭 3 つの位置に**描かれる。点が消えたことも、x が
ずれたことも図からは分からない。兄弟の :func:`plot_series` は同じ状況を
``"x and y must have the same length"`` で拒否していたので、**同じ族の中で
規律が割れていた**(片方だけ直しても再発する型なので、文言も揃えてある)。

空の入力(``axes`` が空の dict)は ValueError。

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
- [poc_beam_modal_video](../../../../examples/poc_beam_modal_video.py) — `py -3.11 examples/poc_beam_modal_video.py`
- [poc_camera_calibration](../../../../examples/poc_camera_calibration.py) — `py -3.11 examples/poc_camera_calibration.py`
- [poc_crack_width_timeseries](../../../../examples/poc_crack_width_timeseries.py) — `py -3.11 examples/poc_crack_width_timeseries.py`
- [poc_moire_alignment](../../../../examples/poc_moire_alignment.py) — `py -3.11 examples/poc_moire_alignment.py`
- [poc_motion_magnification](../../../../examples/poc_motion_magnification.py) — `py -3.11 examples/poc_motion_magnification.py`
- [poc_real_sem_metal_layer](../../../../examples/poc_real_sem_metal_layer.py) — `py -3.11 examples/poc_real_sem_metal_layer.py`
- [poc_real_tless_6dof](../../../../examples/poc_real_tless_6dof.py) — `py -3.11 examples/poc_real_tless_6dof.py`
- [poc_strain_history](../../../../examples/poc_strain_history.py) — `py -3.11 examples/poc_strain_history.py`
- [poc_structure_4d_deterioration](../../../../examples/poc_structure_4d_deterioration.py) — `py -3.11 examples/poc_structure_4d_deterioration.py`
- [poc_superresolution_limits](../../../../examples/poc_superresolution_limits.py) — `py -3.11 examples/poc_superresolution_limits.py`
- [poc_traffic_counting](../../../../examples/poc_traffic_counting.py) — `py -3.11 examples/poc_traffic_counting.py`
- [poc_vial_particle_pod](../../../../examples/poc_vial_particle_pod.py) — `py -3.11 examples/poc_vial_particle_pod.py`
- [poc_wound_area_tracking](../../../../examples/poc_wound_area_tracking.py) — `py -3.11 examples/poc_wound_area_tracking.py`
- [poc_xyt_event_surface](../../../../examples/poc_xyt_event_surface.py) — `py -3.11 examples/poc_xyt_event_surface.py`

## 型が繋がる次の op(`pairs` を入力に取れる)

[label_points](../pointer/label_points.md) · [annotate_invert_path](../overlay/annotate_invert_path.md) · [filled_polygon](../shape/filled_polygon.md)

## 同カテゴリ(`plot`)

[axes_transform](axes_transform.md) · [nice_ticks](nice_ticks.md) · [axes_frame](axes_frame.md) · [grid_lines](grid_lines.md) · [ticks](ticks.md) · [plot_series](plot_series.md)

---
*Provenance: annotate.py — ANNOTATE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
