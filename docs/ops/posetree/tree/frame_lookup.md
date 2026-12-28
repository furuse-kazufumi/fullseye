---
op: frame_lookup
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

# frame_lookup — POSETREE `tree` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.frame_lookup(tree, of=None, seen_from=None, time=None)` (実装を直接呼ぶなら `import posetree; posetree.frame_lookup(tree, of=None, seen_from=None, time=None)`、台帳から引くなら `opsposetree.get("frame_lookup")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

座標 ``of`` を座標 ``seen_from`` から見た姿勢を、木の道をたどって答える。誤差の合計と、一番効く姿勢も。

``time`` [秒]: 道に動く座標がある時は必ず言う。時刻の間は、木の ``root`` に近い方の座標から見て、位置は直線、
回転は球面で補間する。範囲の外は断る(推し量らない)。
保存した木の表も可。 / Accepts trees restored by ``load_json``.

返り値は :func:`frame_pose` と同じ辞書(そのまま別の木に入れられる)に、次を足した物:

* ``path`` — たどった座標の名前(``seen_from`` から ``of`` へ)
* ``covariance`` — 6×6(``seen_from`` の軸、(x, y, z, 回転ベクトル)、角は rad)。**道に誤差の分からない姿勢が
  1 つでもあれば** ``None``
* ``sd_total_length``・``sd_total_deg`` — 位置(木の単位)と向き(度)の誤差の大きさ = **3 軸の合計**(分散の和の平方根)。
  **1 軸あたり**は ``sd_axis_length``(3,)・``sd_axis_deg``(3,)で、:func:`frame_pose` の同じ名前の引数と同じ物。
  分からなければ ``None``
* ``unknown_links`` — 誤差の分からない姿勢の名前 ``(of, seen_from)`` の並び
* ``known_covariance``・``known_sd_total_length``・``known_sd_total_deg`` — 分かっている分だけの合計。全体の誤差ではない
* ``by_link`` — 姿勢ごとの効き ``{of, seen_from, sd_total_length, sd_total_deg}``。``sd_total_length`` には、その姿勢の傾きが先の長さで
  広がった分も入る
* ``main_link_length``・``main_link_deg`` — 位置と向きに一番効く姿勢 ``(of, seen_from)``。不明があれば ``None``
* ``note`` — 注意(無ければ空)

誤差は 1 次の伝播で、姿勢ごとの誤差は互いに独立とみなす。同じ校正から出た 2 つの姿勢のように関係がある時は合わない。
つながっていない座標・知らない名前は ``ValueError``。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_frames_error](../../../../examples/robot_frames_error.py) — `py -3.11 examples/robot_frames_error.py`

## 型が繋がる次の op(`table` を入力に取れる)

[frame_pose_as](../pose/frame_pose_as.md) · [frame_tree](frame_tree.md) · [frame_hand_eye](../measure/frame_hand_eye.md)

## 同カテゴリ(`tree`)

[frame_tree](frame_tree.md)

---
*Provenance: posetree.py — POSETREE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
