---
op: frame_hand_eye
dim: posetree
category: measure
in: table × table
out: table
gpu: なし
examples: [robot_frames_error]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# frame_hand_eye — POSETREE `measure` op

- **データ種**: `table × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.frame_hand_eye(hands, boards, *, camera=None, mounted_on=None, unit=None, time_tol=None)` (実装を直接呼ぶなら `import posefit; posefit.frame_hand_eye(hands, boards, *, camera=None, mounted_on=None, unit=None, time_tol=None)`、台帳から引くなら `opsposetree.get("frame_hand_eye")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

カメラの取り付け位置(手目校正)を、残差と共分散つきで出す。手先のカメラにも、据え置きのカメラにも使う。

``hands``: 腕の姿勢の並び(手先と台の間)。``boards``: 同じ時に撮った校正板の姿勢の並び(板とカメラの間)。どちらも
:func:`frame_pose` で作った物で、向きと単位は姿勢が自分で言うので、逆向きで渡してもよい。i 番目どうしが同じ時刻。
保存した姿勢表も可。 / Accepts pose tables restored by ``load_json``.

ほかの道具の名前との対応(``frame_pose`` に付ける札):

* OpenCV ``R_gripper2base, t_gripper2base`` / ロボットの表示する手先の位置 — ``of="hand", seen_from="base"``
* OpenCV ``R_target2cam, t_target2cam`` / ``solvePnP`` の rvec, tvec / :func:`frame_from_marks` —
  ``of="board", seen_from="camera"``
* OpenCV の答え ``R_cam2gripper`` — ``of="camera", seen_from="hand"``(この関数の答えと同じ向き)
* HALCON ``calibrate_hand_eye`` の ``tool_in_base_pose`` — ``of="hand", seen_from="base"``、``obj_in_cam_pose`` —
  ``of="board", seen_from="camera"``。HALCON の答え ``tool_in_cam_pose``・``base_in_cam_pose`` は、この関数の答えの逆
  (``of="hand"`` か ``"base"``、``seen_from="camera"``)
* ``hand_eye_calibration`` の ``poses_a`` — ``of="hand", seen_from="base"``、``poses_b`` —
  ``of="camera", seen_from="board"``

``camera``: カメラの座標の名前。``mounted_on``: カメラが付いている座標の名前。手先に付けたなら手先(板は台の側に固定)、
据え置きなら台(板は手先に固定)。``unit``: 答えの長さの単位。``time_tol`` [秒]: 組の 2 つが ``time`` を持つ時に許す差。
省くと丸めの差だけ(1e-9 秒か、時刻の桁に対する丸めの大きい方)を許す。別々の時計の時刻なら幅を言う。0 なら厳密。

``hand_eye_calibration`` の答えから始め、「カメラから見た板」のずれが全部の組で一番小さくなるように詰める。位置と回転の
重みは、ずれの大きさから決める。5 組以上。

断る時(``ValueError``):

* 時刻が ``time_tol`` より違う組がある
* 残差が板の動きの 3 割を超える。``hands`` か ``boards`` の片方の札を逆にすると合う時は、そう言う。**両方とも逆だと
  ぴったり合ってしまい、数からは分からない**(答えが、カメラでなく板の姿勢になる)
* 決まらない向きがある。手先を 1 方向にしか回していないと、その軸に沿った位置は決まらない(雑音で決まったように見える
  だけ)。どの向きが決まらないか、どう動かして撮り足すかを言う。2 方向以上に 20〜40° ほど傾けると良い

残差が板の動きの 1 割を超える時と、姿勢の言う誤差の 3 倍を超える時は、``note`` に書いて ``RuntimeWarning`` を出す。

返り値は ``camera`` を ``mounted_on`` から見た :func:`frame_pose` の辞書(共分散つき)に、次を足した物:

* ``residual_rms_length``・``residual_max_length``(``unit``)、``residual_rms_deg``・``residual_max_deg`` — 組ごとの、
  予想した板と測った板のずれ
* ``worst`` — 位置か回転のずれが、ふつうの組に比べて一番大きい組の番号
* ``board`` — 板の姿勢(4×4)。``board_seen_from`` から見た物
* ``n_free`` — 残差の自由度を組の数で数えた物(組の数 − 2)。共分散の標準偏差の当てになり方は、
  およそ ±100/√(2·n_free) %
* ``note`` — 注意(無ければ空)

共分散は、組ごとの雑音が独立で、どの組も同じ大きさとみなす。板の寸法や ``K`` の誤り、腕の寸法の誤りのような、全部の組に
同じように入る誤りは出ない。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_frames_error](../../../../examples/robot_frames_error.py) — `py -3.11 examples/robot_frames_error.py`

## 型が繋がる次の op(`table` を入力に取れる)

[frame_pose_as](../pose/frame_pose_as.md) · [frame_tree](../tree/frame_tree.md) · [frame_lookup](../tree/frame_lookup.md)

## 同カテゴリ(`measure`)

[frame_from_marks](frame_from_marks.md)

---
*Provenance: posefit.py — POSETREE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
