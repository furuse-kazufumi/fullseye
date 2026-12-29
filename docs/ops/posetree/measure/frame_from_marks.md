---
op: frame_from_marks
dim: posetree
category: measure
in: points × keypoints × matrix
out: table
gpu: なし
examples: [robot_frames_error]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# frame_from_marks — POSETREE `measure` op

- **データ種**: `points × keypoints × matrix` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.frame_from_marks(points3d, uv, K, *, uv_order=None, of=None, seen_from=None, unit=None, pixel_sd=None)` (実装を直接呼ぶなら `import posefit; posefit.frame_from_marks(points3d, uv, K, *, uv_order=None, of=None, seen_from=None, unit=None, pixel_sd=None)`、台帳から引くなら `opsposetree.get("frame_from_marks")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

形の分かる印の点と、その画像の点から、部品の姿勢を残差と共分散つきで出す。

``points3d`` (N,3): 部品の座標での印の位置(``unit``)。``uv`` (N,2): 画像の点。``uv_order`` で並びを必ず言う:
``"column_row"``(x, y。OpenCV の点)か ``"row_column"``(配列の添字。HALCON の点)。**平らな印では、並びを
取り違えても残差に出ない**(裏から見た別の姿勢にぴったり合う)。ゆがみは先に ``undistort_points`` で除いておく。
``K``: 内部パラメータ 3×3。

印は 6 点以上。同じ平面にあるなら 4 点(板の四隅など。どの 3 点も一直線に並ばない事)か 5 点でもよい。その時は残差から雑音を測れないので ``pixel_sd`` が要る。
幅が長さの 1 % ほどしかない細長い印は、画像の上で線からの出っ張りが ``pixel_sd`` の 64 倍以上見えていれば受ける。

``of`` は部品、``seen_from`` はカメラの座標の名前。OpenCV の ``solvePnP`` の (rvec, tvec) と同じ向き。

``pixel_sd``: 画像の点の誤差(1 軸の標準偏差、画素)。分かっていれば渡す。省くと残差から測るので、7 点以上が要る。
測った値は点が少ないほど当てにならない(8 点で ±22 % ほど)ので、渡した方が 2 つの答えを見分けやすい。残差が渡した値の
3 倍を超えれば断る。残差が丸めだけ(計算で作った点)なら共分散は 0 で、``note`` に書く。

**平らな印には答えが 2 つある**(遠い・小さい・正面に近いほど見分けにくい)。2 つとも ``candidates`` に入れ、残差で
分けられない時は ``ambiguous=True``、``covariance=None``(不明)にして ``RuntimeWarning`` を出す。ほかの手がかり(置き方など)
で選べるなら ``candidates`` の片方を使う。1 つずつは共分散もついた :func:`frame_pose` の辞書。

返り値は、よく合う方の :func:`frame_pose` の辞書(そのまま :func:`frame_tree` へ)に、次を足した物:
``residual_rms``・``residual_max``(画素、点ごとのずれの長さ)・``worst``(ずれの一番大きい点の番号)・``pixel_sd``
(使った値)・``n_free``(残差の自由度)・``candidates``(1 つか 2 つ。``residual_rms`` つき)・``ambiguous``・``note``。

``K`` の誤差・印の寸法の誤差は共分散に入らない。共分散が決まらない配置(一直線など)と、カメラの後ろに出る答えは
``ValueError``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_frames_error](../../../../examples/robot_frames_error.py) — `py -3.11 examples/robot_frames_error.py`

## 型が繋がる次の op(`table` を入力に取れる)

[frame_pose_as](../pose/frame_pose_as.md) · [frame_tree](../tree/frame_tree.md) · [frame_lookup](../tree/frame_lookup.md) · [frame_hand_eye](frame_hand_eye.md)

## 同カテゴリ(`measure`)

[frame_hand_eye](frame_hand_eye.md)

---
*Provenance: posefit.py — POSETREE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
