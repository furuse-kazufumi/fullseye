---
op: camera_pose_convert
dim: camview
category: camera
in: matrix
out: matrix
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# camera_pose_convert — CAMVIEW `camera` op

- **データ種**: `matrix` → `matrix`
- **呼び出し**: `import fullseye as fs; fs.ledger.camera_pose_convert(pose, from_axes=None, from_direction=None, to_axes='opencv', to_direction='world_to_camera')` (実装を直接呼ぶなら `import camview; camview.camera_pose_convert(pose, from_axes=None, from_direction=None, to_axes='opencv', to_direction='world_to_camera')`、台帳から引くなら `opscamview.get("camera_pose_convert")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

カメラの姿勢 (4,4) を、ある決まりから別の決まりへ書き換える。

``from_axes`` / ``to_axes``: ``"opencv"``・``"opengl"``・``"ros"``(モジュールの説明を参照)。
``from_direction`` / ``to_direction``: ``"world_to_camera"``・``"camera_to_world"``。
元の決まり 2 つは必ず言う(省くと ``ValueError``)。鏡映を含む行列は回転ではないので断る。
世界の座標系には触れない: 世界の上下や左右を変えるものではない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`matrix` を入力に取れる)

[camera_model](camera_model.md) · [camera_convention_find](camera_convention_find.md) · [view_box_to_floor](../to_space/view_box_to_floor.md)

## 同カテゴリ(`camera`)

[camera_model](camera_model.md) · [camera_convention_find](camera_convention_find.md) · [camera_conventions](camera_conventions.md)

---
*Provenance: camview.py — CAMVIEW operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
