---
op: scratch_regions
dim: spc
category: line_defect
in: image2d
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# scratch_regions — SPC `line_defect` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.scratch_regions(image, false_per_image=0.1, *, polarity='dark', reference=None, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None, search='normal')` (実装を直接呼ぶなら `import scratches; scratches.scratch_regions(image, false_per_image=0.1, *, polarity='dark', reference=None, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None, search='normal')`、台帳から引くなら `opsspc.get("scratch_regions")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Find thin dark or light lines (scratches, cracks, fibres) as regions, with the threshold set by the number of false
regions accepted per image.

Limits on photographs of real surfaces, without good images: with its defaults (dark lines only) it covered half or more of 11 of 315 marked lines
on metal, concrete and wood; 5 of 87 photographs without a scratch got a region. An answer without a region does not mean a good
part: try it on your own photographs first (docs/LINE_DEFECTS.en.md).

Parameters
----------
image : 2-D array of gray levels (finite).
false_per_image : the false regions accepted in an image like this one, > 0.
polarity : ``"dark"``, ``"light"`` or ``"both"``.
reference : good images of the same size and setup (one, or a list or an array of several); the way this op
    is meant to be used. Their mean spectrum whitens the background of every image before the line sums, and
    the threshold is where the good images give ``false_per_image`` regions each. Without it the threshold is
    estimated from the opposite polarity of the image itself (with ``"both"``, the polarity with fewer
    regions), which fails on backgrounds whose light and dark sides differ (glints); the result says so then.
widths_px : the line widths looked for; each gives a smoothing scale ``max(0.7, w / 2)``.
lengths_px : the line lengths summed over (the shortest line found is about the shortest length).
background_px : sigma of the Gaussian whose result is taken as the background (lighting, shading).
n_directions : directions over 180 degrees; default ``max(8, round(max(lengths_px) / 2))``.
segments : each line is cut into this many sections; ``kth`` : the score is ``segments`` times the k-th
    smallest section sum (default ``segments // 2``), so a line must be strong in most sections: a spot or a
    glint fills one or two, a scratch all of them. ``kth=1`` asks for all sections (a broken line is missed).
search : ``"normal"``, or ``"thorough"``: without good images marks and edges of the other polarity do not lift the
    threshold, so far fewer scratches are missed on drawn pictures; on photographs of real surfaces ``line_defects`` gained little (what the normal search finds is all in the answer), but edges and letters give more false ones and it takes longer
    (numbers in ``line_defects`` and docs/LINE_DEFECTS.en.md). Do not use it on pictures with letters.

Returns a dict:

* ``labels``: int32 image, 0 = nothing, 1..n = the regions in ``regions``;
* ``regions``: list of dicts with ``label``, ``polarity``, ``center_rc_px``, ``length_px`` (extent along the
  main axis), ``angle_deg``, ``depth_px`` (contrast x width, gray levels x px, read across the line),
  ``width_px`` and ``contrast`` (NaN under 3.5 px), ``area_px``, ``score_z``, ``expected_false`` (false
  regions per image expected at this score or more), ``confidence`` (``exp(-expected_false)``),
  ``strength_vs_background`` (the score over that of the strongest background line expected in one image)
  and ``note``;
* ``score_z``: float32 image of the largest z (of the polarity asked; ``"both"``: the larger of the two);
* ``threshold_z``: the threshold chosen;
* ``notes``: list of strings (streaks along one direction, a threshold that cannot be trusted, how many regions
  were left out because they are the edge between two gray levels and not a scratch);
* ``checked``: what was looked at;
* ``polarity``: the polarity asked (the default looks at dark lines only);
* ``unexamined``: without good images, how many places stand out of the noise (z over 7) but lie under the threshold; a
  note says so (None with ``reference``). It is no sign of a missed scratch: about half of the photographs without one have such places;
* ``detectable`` (None unless ``search="thorough"``): how faint a scratch this answer would still show: ``contrast``, the gray levels from which a
  straight line ``length_px`` = 30 long and ``width_px`` = 2 wide is found in about 9 of 10 cases (in three quarters of
  the directions; ``contrast_worst`` at ``worst_angle_deg`` in the hardest one). Not for the ground beside an edge.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`line_defect`)

[scratch_reference](scratch_reference.md) · [line_reference](line_reference.md) · [line_defects](line_defects.md)

---
*Provenance: scratches.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
