---
op: hand_eye_calibration
dim: calib
category: calibrate
in: 
out: matrix
halcon: hand_eye_calibration
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# hand_eye_calibration — CALIB `calibrate` op

- **データ種**: `なし` → `matrix`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.hand_eye_calibration(poses_a, poses_b)` (実装を直接呼ぶなら `import calib; calib.hand_eye_calibration(poses_a, poses_b)`、台帳から引くなら `opscalib.get("hand_eye_calibration")`)
- **HALCON 相当**: `hand_eye_calibration`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

一連の運動対から AX=XB を解き X(4x4)を推定(hand_eye_calibration)。

fail-closed: 姿勢が 3 未満・組の数が合わない・非有限・相対運動の回転軸が 1 方向にしか
散っていない(X の回転が決まらない)ときは ``ValueError``。

poses_a/poses_b: 4x4 剛体変換のリスト。隣接運動から相対運動を構成。

**向き**(カメラを手先に付けた場合): ``poses_a[i]`` は手先 → ベース(手先座標の点をベース座標へ写す)、
``poses_b[i]`` は **カメラ → 校正板**。返る X はカメラ → 手先。``solve_pnp`` や OpenCV が返すのは
逆向きの校正板 → カメラなので、``np.linalg.inv`` で反転して渡す。
With the camera on the gripper: ``poses_a`` = gripper to base, ``poses_b`` = camera to target
(the inverse of what a PnP solver returns), X = camera to gripper.

AX=XB の回転の残差が運動の回転の 10 % を超えると ``RuntimeWarning`` を出す(X は返す)。
向きの取り違え・組の順番違い・大きな雑音のどれか。

Nearly parallel motion axes can leave the solution weakly constrained even with
a small AX=XB residual. Use motions about well separated axes. :func:`posefit.frame_hand_eye`
also checks weak directions against the residual noise.
運動の回転軸がほぼ平行だと、残差が小さくても解の拘束が弱い。離れた向きの軸を使う。

## 詳しい使い方ガイド

- [camera_calibration ファミリ ガイド](../guides/camera_calibration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`matrix` を入力に取れる)

[project_hom_point_hom_mat3d](../project/project_hom_point_hom_mat3d.md)

## 同カテゴリ(`calibrate`)

[camera_calibration](camera_calibration.md) · [find_marks_and_pose](find_marks_and_pose.md) · [camera_calibration_lm](camera_calibration_lm.md) · [stereo_calibration_lm](stereo_calibration_lm.md)

---
*Provenance: calib.py — CALIB operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
