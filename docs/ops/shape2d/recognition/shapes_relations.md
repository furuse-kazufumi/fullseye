---
op: shapes_relations
dim: shape2d
category: recognition
in: shapetable
out: shapetable
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# shapes_relations — SHAPE2D `recognition` op

- **データ種**: `shapetable` → `shapetable`
- **呼び出し**: `import fullseye as fs; fs.ledger.shapes_relations(table, tol_px=0.5)` (実装を直接呼ぶなら `import shapefeat; shapefeat.shapes_relations(table, tol_px=0.5)`、台帳から引くなら `opsshape2d.get("shapes_relations")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

形の表(shapetable)に、形どうしの関係を付け直して返す(同じ寸法・同心・等間隔・平行・対称など)。

Re-derive the relations between the shapes of a table and return a new table. ``detect_shapes`` calls this
already; call it again to change the tolerance or after editing rows by hand. 行の ``size`` は形の値(``r``・
``l1`` …)から出し直す(手で直した寸法は ``size_sd`` が None になる)。
多角形と閉じた輪郭の面積・中心、長方形の ``segments``、線と弧の両端・向き・角も、今の形の値に合わせる。
``rms_px``・``max_dev_px``・``coverage``・``certainty``・明るさ・``within`` は検出した時の測定のまま残る。

関係 / relations (``table["relations"]``、長さは表の ``unit``、位置は画素):
  ``equal_size``        同じ型で寸法が等しい組。``value``(平均)・``spread``(最大 − 最小)
  ``concentric``        円・楕円・円弧の中心が一致。``same_center`` は長方形・長穴を含む組
  ``equal_spacing``     同じ寸法の形が 1 列に等間隔(3 個以上、``members`` は並び順)。``pitch``・``angle_deg``
  ``grid``              同じ寸法の形が nx × ny の格子。``pitch_x``・``pitch_y``・``angle_deg``
  ``circular_pattern``  同じ寸法の形が円周に等角度で 1 周。``pitch_diameter``・``step_deg``・``cx``・``cy``
  ``parallel``・``perpendicular``  直線・長方形・長穴の向き(長方形は長い辺の向き、正方形は両方)
  ``mirror_symmetry``   閉じた形の全部が互いに写る軸。``axes``(cx, cy, angle_deg, max_dev_px)

許容差は画素で 1 つだけ: 位置と寸法は ``tol_px`` 以内、向きは短い方の長さの両端のずれが ``tol_px`` 以内
(上限 2°)。同じ寸法の組は、どの 2 つの差も ``tol_px`` 以内。格子・等間隔・対称は位置の誤差が両側から入るので 2 倍まで許す。表の ``edge_noise_px`` が大きい
時は許容差をその 4 倍まで広げ、使った値を ``relation_tol_px`` に書く。**関係は許容差の中で一致したという
測定であって、設計の意図ではない** —— 差は ``spread``・``max_dev_*`` で確かめられる。``profile`` と
``polygon`` の辺は平行・直交の対象にしない(辺は ``segments`` にある)。

Raises: ValueError(表でない、``tol_px`` が正でない)。

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`shapetable` を入力に取れる)

[shapes_image](shapes_image.md) · [shapes_text](shapes_text.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [annotate_shapes](annotate_shapes.md) · [shapes_drawing](shapes_drawing.md)

## 同カテゴリ(`recognition`)

[detect_shapes](detect_shapes.md) · [shapes_image](shapes_image.md) · [shapes_text](shapes_text.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [annotate_shapes](annotate_shapes.md) · [shapes_drawing](shapes_drawing.md)

---
*Provenance: shapefeat.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
