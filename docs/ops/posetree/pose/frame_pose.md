---
op: frame_pose
dim: posetree
category: pose
in: matrix
out: table
gpu: なし
examples: [robot_frames_error]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# frame_pose — POSETREE `pose` op

- **データ種**: `matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.frame_pose(value, *, of=None, seen_from=None, layout=None, unit=None, quaternion=None, order=None, angle_unit=None, covariance=None, covariance_axes=None, sd_axis_length=None, sd_axis_deg=None, time=None, rotation_tol=0.0001)` (実装を直接呼ぶなら `import posetree; posetree.frame_pose(value, *, of=None, seen_from=None, layout=None, unit=None, quaternion=None, order=None, angle_unit=None, covariance=None, covariance_axes=None, sd_axis_length=None, sd_axis_deg=None, time=None, rotation_tol=0.0001)`、台帳から引くなら `opsposetree.get("frame_pose")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

姿勢を 1 つ、どの座標をどこから見た物か・書き方・単位を言って、決まった形の辞書にする。

``of`` を ``seen_from`` から見た姿勢: 行列は ``p_seen_from = T @ p_of``。どちらの名前も省けない。

``layout``(省けない)と ``value``:

* ``"matrix"`` — 4×4。``hand_eye_calibration`` の答え(カメラ → 手先)は ``of="camera", seen_from="hand"``。
  3×3 の部分は直交と行列式 +1 を ``rotation_tol`` まで確かめる
* ``"rotation_translation"`` — ``(R, t)``・``(R, t, 残差)``(``solve_pnp``)・``R`` と ``t`` を持つ辞書や物
  (``find_surface_pose``・``CameraModel``)。どれも物(世界)の点をカメラの座標へ写すので ``seen_from`` がカメラ。
  ``found=False`` の答えは断る
* ``"translation_euler"`` / ``"euler_translation"`` — 6 要素。``order`` と ``angle_unit`` も要る。``pose_compose`` の
  仲間は ``"translation_euler"``、``hom_mat3d_to_pose`` は ``"euler_translation"``(どちらも ``order="xyz"``、rad)
* ``"translation_quaternion"`` / ``"quaternion_translation"`` — 7 要素。``quaternion="wxyz"``(Fullseye・MuJoCo)か
  ``"xyzw"``(ROS・scipy)も要る
* ``"translation_rotvec"`` / ``"rotvec_translation"`` — 6 要素。``angle_unit`` も要る。``pose_graph`` は後の方(rad)

``unit``: ``"m"`` ``"cm"`` ``"mm"`` ``"um"``。``time``: 秒。動く座標だけに書く。

誤差は 2 通りで言える。言わなければ**不明**(0 ではない):

* ``sd_axis_length``(``unit`` の長さ)と ``sd_axis_deg``(度) — **1 軸あたり**の標準偏差。数 1 つ(3 軸に同じ)か
  3 つ(``seen_from`` の x, y, z)。2 つとも書く。誤差が無いなら両方に 0
* ``covariance`` 6×6 — (x, y, z, 回転ベクトル x, y, z)、長さは ``unit``、角は rad。``covariance_axes`` に
  ``"seen_from"`` か ``"of"``(どちらの座標の軸で書いたか)も要る

よその名前との対応(どれも「``of`` の点を ``seen_from`` の座標へ写す」): OpenCV ``R_gripper2base`` は
``of="gripper", seen_from="base"``、``R_target2cam`` と ``solvePnP`` の答えは ``of="target", seen_from="camera"``、
``R_cam2gripper`` は ``of="camera", seen_from="gripper"``。HALCON の ``tool_in_base_pose`` は
``of="tool", seen_from="base"``(「A In B」の A が ``of``)。ROS は parent = ``seen_from``、child = ``of``。

返り値: ``{kind, of, seen_from, unit, matrix (4,4), covariance (6,6) か None, time}``。共分散は ``seen_from`` の軸に直してある。

Example::

    hand_eye = frame_pose(X, of="camera", seen_from="hand", layout="matrix", unit="mm", sd_axis_length=0.3,
                          sd_axis_deg=0.05)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_frames_error](../../../../examples/robot_frames_error.py) — `py -3.11 examples/robot_frames_error.py`

## 型が繋がる次の op(`table` を入力に取れる)

[frame_pose_as](frame_pose_as.md) · [frame_tree](../tree/frame_tree.md) · [frame_lookup](../tree/frame_lookup.md) · [frame_hand_eye](../measure/frame_hand_eye.md)

## 同カテゴリ(`pose`)

[frame_pose_as](frame_pose_as.md)

---
*Provenance: posetree.py — POSETREE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
