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
version: 1.4.5  # fullseye lib version this note was generated for
---

# line_defects — SPC `line_defect` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.line_defects(image, false_per_image=0.1, *, score_map=None, threshold=None, reference=None, polarity='both', region=None, min_length_px=None, max_width_px=24.0, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None, search='normal')` (実装を直接呼ぶなら `import linedefects; linedefects.line_defects(image, false_per_image=0.1, *, score_map=None, threshold=None, reference=None, polarity='both', region=None, min_length_px=None, max_width_px=24.0, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None, search='normal')`、台帳から引くなら `opsspc.get("line_defects")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Find line defects such as scratches and cracks and measure each one: ends, length, width, contrast and direction, with
error bands.

Limits on photographs of real surfaces, without good images: of 369 marked lines on metal, concrete, plaster and wood the default covered half or
more of 19, and ``search="thorough"`` of 36. Of 87 photographs without a scratch 32 and 58 got at least one line. The better numbers
under *search* are from drawn pictures. An answer without a line does not mean a good part: try it on your own photographs first
(docs/LINE_DEFECTS.en.md).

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
search : ``"normal"``, or ``"thorough"``: fewer missed scratches for more false ones and more time. Measured without
    good images on drawn pictures (for real ones see above), a scratch counting as found when the labels (2 px wider) cover 30 % of its true
    centre line: missed 57 of 626 (normal 316), 30 of 116 beside edges (109), 16 of 29 on plates with holes (22); a
    false line on 41 of 360 pictures without a scratch (normal 21), 11 of the 41 with letters: do not use it on
    pictures with letters. Waiting time 1.9 times in the median and up to 4 times on pictures with edges or letters,
    1.1 times on others. Every line of the normal search is in the answer. On parts with
    letters ``reference`` is the better way; on plates with rows of holes it misses more than ``"thorough"``.

Returns
-------
dict with ``lines`` (list of dicts: ``label``, ``polarity``, ``ends_rc_px`` and ``ends_err_px``, ``length_px`` and
``length_err_px``, ``width_px`` and ``width_err_px`` (NaN under 2 px), ``angle_deg`` and ``angle_err_deg``,
``contrast`` and ``contrast_err`` (gray levels), ``straightness_px``, ``continuity``, ``gaps``, ``area_px``,
``depth_px`` and ``depth_err_px`` (contrast times width, gray levels x px), ``read_on``, ``note``, ``score``,
``expected_false`` where the threshold was counted), ``other_regions`` (regions above the threshold
that are not line-shaped: ``center_rc_px``, ``area_px``, ``score``, ``polarity``, ``reason``), ``labels`` (int32: 1..n the
lines, 0 elsewhere), ``score`` (the map cut), ``threshold``, ``notes``, ``checked``, ``polarity`` (as asked) and
``unexamined``: without good images, how many places stand out of the noise (z over 7) but lie under the threshold (a
note says so; None with ``reference`` or ``score_map``). It is no sign of a missed scratch: about half of the photographs without
a scratch have such places too. With ``search="thorough"`` also ``detectable`` (else None): how
faint a line this answer would still show (``contrast`` in gray levels from which a straight line ``length_px`` = 30
long and ``width_px`` = 2 wide is found in about 9 of 10 cases, ``contrast_worst`` in the hardest direction; None with
``score_map``; without a line the first note says it too), and each line has ``contrast_peak``, ``contrast_resolved``
and ``width_est_px`` (see the module text).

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
