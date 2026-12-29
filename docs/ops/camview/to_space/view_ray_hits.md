---
op: view_ray_hits
dim: camview
category: to_space
in: camera × keypoints × mesh
out: table
gpu: なし
examples: [camera_click_to_grasp]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# view_ray_hits — CAMVIEW `to_space` op

- **データ種**: `camera × keypoints × mesh` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_ray_hits(cam, uv, objects) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_ray_hits(cam, uv, objects) -> 'dict'`、台帳から引くなら `opscamview.get("view_ray_hits")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画素の視線が当たる所を、手前から順に**全部**返す。

``uv`` (N,2) = (列, 行)。``objects`` は :func:`view_render` と同じ(``"gs"`` だけは面が無いので断る。描いた深さを
:func:`view_pixels_to_points` に渡す)。隠れた物も、裏側の面も返す。同じ所をもう一度クリックして奥の物へ移るには、
``first_of_object`` が True の行を順に使う。

返り値 — 当たり 1 つに 1 行(視線の順、その中は手前から): ``ray``(``uv`` の何番目か)・``order``(その視線の中で 0, 1, 2, ...)・
``depth``(光軸の向き)・``range``(視線に沿った長さ)・``points`` (M,3) 世界・``object_id``・``face_id``・``point_id``
(:func:`view_render` と同じ番号)・``normal`` (M,3)(世界。面の巻き順の外向き、点は NaN)・``from_outside``(外側から
当たった = 入る所。閉じた形では True と False が交互)・``first_of_object``・``n_faces``。
視線ごと: ``n_hits`` (N,)・``reason``(当たりが無い理由、ある時は空)・``in_image``。

2 つの三角形の境の辺に当たった時、同じ物・同じ向きの面で深さの差が相対 1e-9 以内のものは 1 行にまとめ(小さい番号の面)、
まとめた数を ``n_faces`` に書く。点は、画素からの距離が ``radius_px`` 以内のものを当たりとする(0 なら同じ画素に入る点)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [camera_click_to_grasp](../../../../examples/camera_click_to_grasp.py) — `py -3.11 examples/camera_click_to_grasp.py`

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_space`)

[view_pixels_to_rays](view_pixels_to_rays.md) · [view_pixels_to_points](view_pixels_to_points.md) · [view_region_to_points](view_region_to_points.md) · [view_box_to_floor](view_box_to_floor.md) · [view_point_uncertainty](view_point_uncertainty.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
