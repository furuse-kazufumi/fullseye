---
op: annotate3d_scale_bar
dim: 3d
category: annotate3d
in: image2d
out: image2d
gpu: あり(許可リスト)
examples: [annotate3d_figure]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# annotate3d_scale_bar — 3D `annotate3d` op

- **データ種**: `image2d` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.annotate3d_scale_bar(img, origin, direction, length, pose, K, unit='', depth=None, color='neutral', width=2.0, tick=8.0, font_size=12, label_fmt='{:g}', box_alpha=0.55, text_color=None, occlusion_tol=0.01, scheme='okabe_ito', font_path=None)` (実装を直接呼ぶなら `import annotate3d; annotate3d.annotate3d_scale_bar(img, origin, direction, length, pose, K, unit='', depth=None, color='neutral', width=2.0, tick=8.0, font_size=12, label_fmt='{:g}', box_alpha=0.55, text_color=None, occlusion_tol=0.01, scheme='okabe_ito', font_path=None)`、台帳から引くなら `ops3d.get("annotate3d_scale_bar")`)
- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device="auto"` は測った大きさ(4,194,304 画素)以上で GPU を選ぶ

## 使い方

画像(image2d)を返す: メッシュ単位で ``length`` のバーを面上に置いて射影する。

バーは ``origin`` から ``direction``(正規化)に ``length`` 進む 3-D 線分で、
**射影後の画素長は視線に対する傾きで縮む**(遠近と短縮を正直に見せる)。
像面に平行なら画素長は ``f * length / z`` ―― tests が確かめる。

Raises
------
ValueError
    direction がゼロ、length が非正、端点がカメラの後ろ / 画像の外。

手順: ``p1 = origin + direction / |direction| * length`` を作り、``origin`` と
``p1`` を射影(``annotate3d_project`` と同じ慣習)。両端の画素を結ぶ線と、
両端に長さ ``tick`` [px] の垂直な目盛を描き(``_bar_with_ticks``)、線の中点から
画面上側(row が小さい側)へ ``tick/2 + 4`` px 離した位置に
``label_fmt.format(length) + " " + unit`` の文字箱を置く。

引数:
- ``origin`` ``(3,)``、``direction`` ``(3,)``(向きだけ使う。長さは無視、ゼロは
  拒否)、``length``: メッシュ単位の長さ(``> 0``、``1e-300`` 以上)。
- ``unit``: 文字列(空なら数値だけ)。``label_fmt``: ``str.format`` の書式
  (既定 ``"{:g}"``)。
- ``width`` [px] ``>= 0.5``、``tick`` [px] ``>= 0``(0 で目盛なし)、``font_size`` /
  ``box_alpha`` / ``text_color`` / ``font_path``: 文字箱の見た目。
- ``depth``: 前方距離画像。**両端とも**隠れていれば線を破線にする。
- ``color``: 既定 ``"neutral"``(役割名)。``scheme``: 色名の配色。``occlusion_tol``: ``[0, 1)``。

返り値: 描画済みの新しい画像(float64 ``[0, 1]``)。

エラーになる条件: ``direction`` のノルムが 1e-12 未満 / ``length <= 0`` /
どちらかの端点が ``z <= 1e-9`` / **どちらかの端点が画像の外**(この op は
``in_image`` を両端に要求する — 矢印と違い枠外は拒否) / 姿勢・``K``・``depth``
の不正 / 文字箱が収まらない。

注意: 画素上の長さは視線に対する傾きで短縮する(像面に平行なら
``f * length / z`` px)。奥行き方向に置くと短く見えるが、それが正直な射影。
2 点間の実測値を示すなら ``annotate3d_measure``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [annotate3d_figure](../../../../examples_3d/annotate3d_figure.py) — `py -3.11 examples_3d/annotate3d_figure.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

[fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fit_poly_surface](../surface_fit/fit_poly_surface.md) · [eval_poly_surface](../surface_fit/eval_poly_surface.md) · [surface_form_error](../surface_fit/surface_form_error.md) · [background_flatten](../surface_fit/background_flatten.md) · [polar_unwrap](../curvilinear/polar_unwrap.md) · [cylinder_flatten](../curvilinear/cylinder_flatten.md) · [cone_flatten](../curvilinear/cone_flatten.md)

## 同カテゴリ(`annotate3d`)

[annotate3d_project](annotate3d_project.md) · [annotate3d_arrow](annotate3d_arrow.md) · [annotate3d_label](annotate3d_label.md) · [annotate3d_axes](annotate3d_axes.md) · [annotate3d_bbox](annotate3d_bbox.md) · [annotate3d_measure](annotate3d_measure.md)

---
*Provenance: annotate3d.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
