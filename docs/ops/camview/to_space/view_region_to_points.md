---
op: view_region_to_points
dim: camview
category: to_space
in: camera × depth
out: table
gpu: なし
examples: [camera_click_to_grasp]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# view_region_to_points — CAMVIEW `to_space` op

- **データ種**: `camera × depth` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_region_to_points(cam, view, *, mask=None, box_xyxy=None, contour_xy=None, contour_rc=None, fill=True, object_id=None, one_surface=False, at_xy=None, depth_sd=None) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_region_to_points(cam, view, *, mask=None, box_xyxy=None, contour_xy=None, contour_rc=None, fill=True, object_id=None, one_surface=False, at_xy=None, depth_sd=None) -> 'dict'`、台帳から引くなら `opscamview.get("view_region_to_points")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像の領域・矩形・輪郭 → その中に見えている 3-D の点の組と、その位置・向き。

``view``: :func:`view_render` の返り値か、深さ画像 (H,W)(深度カメラのものも可)。範囲は 1 つだけ選ぶ:
``mask`` (H,W) / ``box_xyxy`` = (列0, 行0, 列1, 行1)、両端の画素を含む / ``contour_xy`` (N,2) = (列, 行) か
``contour_rc`` (N,2) = (行, 列)。輪郭は内側を塗って使い、``fill=False`` なら輪郭の点だけを順に返す。
``object_id``: その番号の画素だけ使う(``view`` が :func:`view_render` の時)。

返り値: ``points`` (M,3) 世界、``uv`` (M,2)、``object_id`` (M,)(番号の無い ``view`` では None)、``n_pixels``(範囲の画素)、
``n_missing``(深さが無くて落とした画素。``fill=False`` では落とさず NaN のまま残す)、``n_other``(他の番号で落とした画素)、
``n_off_surface``(別の面として落とした画素)、``objects``(中に見えた番号 → 画素数)、``frame``、``reason``(点が無い時の理由、
または ``at_xy`` の画素が返した面に載っていない時の説明。普通は空)。

``one_surface=True``: 範囲の中の平らな面 1 枚だけを残す。箱の上の面と側面のように、同じ物の 2 つの面を分けるのに使う。
``at_xy`` = (列, 行) を渡すとその画素を含む面(まわりの面より小さくてもよい。2x2 画素から)、渡さなければ一番広い面。
その画素に深さが無ければ隣の画素の面。その画素だけ深さが飛んでいる時は、まわりの面を返して
``reason`` に書く。1 画素の幅にしか見えない面は平面が決まらないので、別の面で代わりにせず、点は無しで ``reason`` に書く。
1/深さは平らな面の上で画素の一次式になる事を使い、
3x3 画素の平均のずれで分けるので、雑音より小さい段差の縁の画素も落とせる。``depth_sd``: 深さの雑音の標準偏差。None なら
隣の画素との差から見積もる。雑音が隣の面との 1 画素あたりの段差より大きい時は、縁で 1〜2 画素ぶん広く残る。段差の 3 倍ほどに
なると面を取り違える事がある(``frame`` の ``extent``・``flatness`` で気づける)。

``frame``: 見えている面を 1 枚の平らな板とみなした時の位置と向き。``center``、``axes`` (3,3)(行 = 長い向き、短い向き、
カメラの側を向く法線の右手系)、``extent``(長い向き・短い向きの幅)、
``extent_tol``(その幅の、1 画素分の長さ。縁の位置は画素の粗さまでしか決まらない)、``flatness``(面からのずれの RMS)、
``axes_ok``(長短の差が 5 % 未満で面の中の向きが決まらない時 False)。画素の密度の違い(近い所・正面ほど密)は、1 画素が占める
面積で直す。幅は、画素の視線とその板の交点で測る(斜めから見た時、深さの雑音で点が視線に沿って動いて幅が広がるのを
避ける)。見えない側は入らないので、``center`` は物の中心ではなく見えている面の中心。点が 3 つ未満か 1 本の線なら None。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [camera_click_to_grasp](../../../../examples/camera_click_to_grasp.py) — `py -3.11 examples/camera_click_to_grasp.py`

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_space`)

[view_pixels_to_rays](view_pixels_to_rays.md) · [view_pixels_to_points](view_pixels_to_points.md) · [view_ray_hits](view_ray_hits.md) · [view_box_to_floor](view_box_to_floor.md) · [view_point_uncertainty](view_point_uncertainty.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
