---
op: camera_convention_find
dim: camview
category: camera
in: matrix × matrix × points × keypoints
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# camera_convention_find — CAMVIEW `camera` op

- **データ種**: `matrix × matrix × points × keypoints` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.camera_convention_find(pose, K, points, uv, *, dist=None, tol_px=2.0) -> 'dict'` (実装を直接呼ぶなら `import camview; camview.camera_convention_find(pose, K, points, uv, *, dist=None, tol_px=2.0) -> 'dict'`、台帳から引くなら `opscamview.get("camera_convention_find")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

姿勢の数字がどの決まりかを、点と画素の組から見つける。

``points`` (N,3) 世界の点と、それが写っている画素 ``uv`` (N,2)(列, 行)を渡す。3 組の軸 × 2 つの向きの 6 通りで
写し、ずれの中央値を比べる。返り値: ``axes``・``direction``(決まらなければ None)、``error_px``、``table``(6 通り、
ずれの小さい順。点が後ろへ回る決まりは ``inf``)、``swapped``(画素が (行, 列) の順だった時 True)、``reason``。
2 つ以上が ``tol_px`` に入る時は選ばず None にし、その名前を ``reason`` に書く。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[view_carry_to_points](../carry/view_carry_to_points.md) · [view_carry_to_faces](../carry/view_carry_to_faces.md) · [view_carry_to_image](../carry/view_carry_to_image.md)

## 同カテゴリ(`camera`)

[camera_model](camera_model.md) · [camera_pose_convert](camera_pose_convert.md) · [camera_conventions](camera_conventions.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
