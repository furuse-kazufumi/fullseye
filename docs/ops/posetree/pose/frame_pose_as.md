---
op: frame_pose_as
dim: posetree
category: pose
in: table
out: matrix
gpu: なし
examples: [robot_frames_error]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# frame_pose_as — POSETREE `pose` op

- **データ種**: `table` → `matrix`
- **呼び出し**: `import fullseye as fs; fs.ledger.frame_pose_as(pose, layout=None, *, unit=None, quaternion=None, order=None, angle_unit=None)` (実装を直接呼ぶなら `import posetree; posetree.frame_pose_as(pose, layout=None, *, unit=None, quaternion=None, order=None, angle_unit=None)`、台帳から引くなら `opsposetree.get("frame_pose_as")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

姿勢の辞書を、よその書き方(行列・四元数・6 要素)の数に書き出す。

``frame_pose`` の逆。``layout``・``unit``・``quaternion``・``order``・``angle_unit`` の意味も同じで、要る物は必ず言う。
返り値は ``"matrix"`` が (4,4)、``"rotation_translation"`` が ``(R, t)``、ほかは 6 か 7 個の数。
保存した姿勢表も可。 / Accepts pose tables restored by ``load_json``.

四元数は w ≥ 0 の側で返す。角 3 つの書き方では、真ん中の角が特異な所(``xyz`` なら ±90°)だと残りの 2 つが決まらないので断る。
断るのは特異な所から 5e-7 rad(0.00003°)以内だけ: 単精度の丸めでもそれだけずれるので、残りの 2 つは丸めを読んだ数になる。
その外でも、近いほど最初と最後の角は姿勢の誤差に敏感になる(誤差 ÷ 特異な所からの角)。共分散のある姿勢で、その標準偏差が
10° を超える時は ``RuntimeWarning``。3 つを合わせた向きは、その時も正しい。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_frames_error](../../../../examples/robot_frames_error.py) — `py -3.11 examples/robot_frames_error.py`

## 型が繋がる次の op(`matrix` を入力に取れる)

[frame_pose](frame_pose.md) · [frame_from_marks](../measure/frame_from_marks.md)

## 同カテゴリ(`pose`)

[frame_pose](frame_pose.md)

---
*Provenance: posetree.py — POSETREE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
