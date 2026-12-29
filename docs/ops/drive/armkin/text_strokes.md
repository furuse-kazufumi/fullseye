---
op: text_strokes
dim: drive
category: armkin
in: any × scalar
out: table
gpu: なし
examples: [arm_writes_text]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# text_strokes — DRIVE `armkin` op

- **データ種**: `any × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.text_strokes(text: 'str', height_m: 'float', *, font_path=None, spacing: 'float' = 1.0) -> 'dict'` (実装を直接呼ぶなら `import strokefont; strokefont.text_strokes(text: 'str', height_m: 'float', *, font_path=None, spacing: 'float' = 1.0) -> 'dict'`、台帳から引くなら `opsdrive.get("text_strokes")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

A line of text as strokes for a pen: polylines in metres, x to the right, y up from the base line.

``height_m`` is the height of a capital. ASCII uses the built-in single-line letters (Hershey Roman simplex, free to
pass on; see the text of the module). Every other character is thinned from the font file ``font_path``, which needs
Pillow and scikit-image; without one it is refused. The terms of that font are for the caller to check.
A dot becomes a short line. A letter and a mark written apart, as in file names of macOS, become one character; a mark
that stays apart is refused, since it cannot be placed. All other characters are drawn in the form given, also the old
forms of names (CJK compatibility ideographs); if the font lacks one, that is said and nothing is put in its place. ``spacing`` stretches the
advance. Returned: ``strokes`` (list of (K, 2)), ``text`` (as laid out), ``char_index`` (which character of it each belongs to), ``width_m``,
``height_m`` and ``source`` per character (``hershey``, ``font`` or ``space``).

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_writes_text](../../../../examples/arm_writes_text.py) — `py -3.11 examples/arm_writes_text.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: strokefont.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
