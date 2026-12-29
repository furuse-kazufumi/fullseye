---
op: frame_tree
dim: posetree
category: tree
in: table
out: table
gpu: なし
examples: [robot_frames_error]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# frame_tree — POSETREE `tree` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.frame_tree(poses, *, unit=None, root=None, max_gap=None, on_mismatch='refuse')` (実装を直接呼ぶなら `import posetree; posetree.frame_tree(poses, *, unit=None, root=None, max_gap=None, on_mismatch='refuse')`、台帳から引くなら `opsposetree.get("frame_tree")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

姿勢の組を、名前でたどれる座標の木にまとめる。

``poses``: :func:`frame_pose` で作った姿勢の並び。``unit``: 木の長さの単位(省けない。姿勢ごとの単位から直す)。
向きはどちらで渡してもよい(「カメラを手先から」と「手先をカメラから」は同じつなぎ)。
保存した姿勢表も可。 / Accepts pose tables restored by ``load_json``.

**動く座標**は、同じ組を ``time`` つきで 2 つ以上渡す。時刻は組ごとに全部違う事。その時は ``root``(動かない座標の名前、
例 ``"base"``)も必ず言う。時刻の間は、``root`` に近い方の座標から見た遠い方の座標の、位置を直線・回転を球面で補間する。
見る側で道すじが変わる(台から見て真っすぐな動きは、手先から見ると曲がる)ので、姿勢を渡す向きや順番では決めない。
``max_gap`` [秒] を超えて空いた所は :func:`frame_lookup` が補間を断る。

木にならない時:

* 同じ組を 2 回(時刻なし)入れて食い違う、または輪になる → ``on_mismatch="refuse"``(既定)は、食い違いの大きさを
  書いた ``ValueError``。``"report"`` は、後から来た方を道に使わず、``mismatches`` に
  ``{of, seen_from, through, length, deg}`` を入れて返す(平均はしない)。丸めの差で合う輪は食い違いに数えない
* 同じ組で、同じ値(丸めの差だけ)なら 1 つにまとめる。ただし誤差は、言っている方を取る
* つながっていない座標があってもよい。その間をたずねた時に :func:`frame_lookup` が断る

返り値: ``{kind, unit, root, frames, links, mismatches, max_gap}``。``links`` は ``{of, seen_from, samples}`` の並び。

Example::

    tree = frame_tree([base_hand, hand_camera, camera_part], unit="mm")
    part = frame_lookup(tree, of="part", seen_from="base")

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_frames_error](../../../../examples/robot_frames_error.py) — `py -3.11 examples/robot_frames_error.py`

## 型が繋がる次の op(`table` を入力に取れる)

[frame_pose_as](../pose/frame_pose_as.md) · [frame_lookup](frame_lookup.md) · [frame_hand_eye](../measure/frame_hand_eye.md)

## 同カテゴリ(`tree`)

[frame_lookup](frame_lookup.md)

---
*Provenance: posetree.py — POSETREE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
