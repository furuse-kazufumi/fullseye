---
op: view_point_uncertainty
dim: camview
category: to_space
in: camera × keypoints
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# view_point_uncertainty — CAMVIEW `to_space` op

- **データ種**: `camera × keypoints` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.view_point_uncertainty(cam, uv, depth=None, *, plane=None, pixel_sd=0.0, depth_sd=0.0, focal_sd=0.0, center_sd=0.0, rotation_sd=0.0, position_sd=0.0) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.view_point_uncertainty(cam, uv, depth=None, *, plane=None, pixel_sd=0.0, depth_sd=0.0, focal_sd=0.0, center_sd=0.0, rotation_sd=0.0, position_sd=0.0) -> 'dict'`、台帳から引くなら `opscamview.get("view_point_uncertainty")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画素から出した 3-D の位置の誤差を、大きさと向きで。

点は ``uv`` (N,2) と ``depth`` (N 個、光軸の向き) から、または ``plane=(point, normal)`` との交点(床の上の位置など)から出す。
どちらか 1 つを渡す。誤差はどれも標準偏差で、互いに独立とみなす:

``pixel_sd`` [px] (u と v それぞれ)・``depth_sd`` [世界の単位] (1 つか N 個。ステレオなら ``z**2 * 視差の誤差 / (f * 基線)``)・
``focal_sd`` [px] (fx と fy に共通)・``center_sd`` [px] (cx, cy それぞれ)・``rotation_sd`` [rad] (カメラの x, y, z 軸の
まわりそれぞれ。1 度は 0.01745)・``position_sd`` [世界の単位] (カメラの位置の x, y, z それぞれ)。

返り値: ``points`` (N,3)・``cov`` (N,3,3)(世界の系)・``sd`` (N,3)(誤差の楕円体の半径、大きい順)・``axes`` (N,3,3)
(行 = その向き、世界の単位ベクトル)・``sd_xyz`` (N,3)(世界の軸ごと)・``along_view`` (N,)(視線に沿った標準偏差)・
``by_source``({原因の名前: (N,) その原因だけの時の sqrt(trace)})・``main_source``(N 個、一番効く原因。誤差が全部 0 なら空)・
``ok``・``reason``。

一次の伝播なので、誤差が小さい時の値。視線と面がなす角が誤差と同じくらい小さい所(遠くの床)では実際より小さく出るので、
面と視線のなす角の誤差が角そのものの 1/5 を超える点には ``reason`` に書く(値は返す)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`to_space`)

[view_pixels_to_rays](view_pixels_to_rays.md) · [view_pixels_to_points](view_pixels_to_points.md) · [view_ray_hits](view_ray_hits.md) · [view_region_to_points](view_region_to_points.md) · [view_box_to_floor](view_box_to_floor.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
