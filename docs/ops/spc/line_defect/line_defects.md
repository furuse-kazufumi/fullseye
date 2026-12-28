---
op: line_defects
dim: spc
category: line_defect
in: image2d
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# line_defects — SPC `line_defect` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.line_defects(image, false_per_image=0.1, *, score_map=None, threshold=None, reference=None, polarity='both', region=None, min_length_px=None, max_width_px=24.0, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None)` (実装を直接呼ぶなら `import linedefects; linedefects.line_defects(image, false_per_image=0.1, *, score_map=None, threshold=None, reference=None, polarity='both', region=None, min_length_px=None, max_width_px=24.0, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None)`、台帳から引くなら `opsspc.get("line_defects")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Find line defects such as scratches and cracks and measure each one: ends, length, width, contrast and direction, with
error bands.

Parameters
----------
image : 2-D gray image (finite).
false_per_image : false regions accepted per image like this one, > 0 (with ``reference`` or neither).
score_map, threshold : a map of the image's shape (higher = more anomalous) and the threshold to cut it at;
    the regions are its 8-connected parts above it (3 px or more). Give both or neither.
reference : 3 or more good images, or ``line_reference`` of them.
polarity : ``"dark"``, ``"light"`` or ``"both"``: which lines to keep (a region's polarity is the sign of the
    smoothed image minus its background in the region).
region : boolean image of the image's shape; only lines whose centre is inside it count, up to its border.
min_length_px : shortest line (default the shortest of ``lengths_px``).
max_width_px : widest line measured across (the profile spans twice this).
widths_px, lengths_px, background_px, n_directions, segments, kth : the line score (``scratches``).

Returns
-------
dict with ``lines`` (list of dicts: ``label``, ``polarity``, ``ends_rc_px`` and ``ends_err_px``, ``length_px`` and
``length_err_px``, ``width_px`` and ``width_err_px`` (NaN under 2 px), ``angle_deg`` and ``angle_err_deg``,
``contrast`` and ``contrast_err`` (gray levels), ``straightness_px``, ``continuity``, ``gaps``, ``area_px``,
``depth_px`` and ``depth_err_px`` (contrast times width, gray levels x px), ``read_on``, ``note``, ``score``,
``expected_false`` where the threshold was counted), ``other_regions`` (regions above the threshold
that are not line-shaped: ``center_rc_px``, ``area_px``, ``score``, ``polarity``, ``reason``), ``labels`` (int32: 1..n the
lines, 0 elsewhere), ``score`` (the map cut), ``threshold``, ``notes`` and ``checked``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`line_defect`)

[scratch_reference](scratch_reference.md) · [scratch_regions](scratch_regions.md) · [line_reference](line_reference.md)

---
*Provenance: linedefects.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
