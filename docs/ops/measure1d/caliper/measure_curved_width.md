---
op: measure_curved_width
dim: measure1d
category: caliper
in: image2d
out: table
gpu: なし
examples: [example_curved_width]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# measure_curved_width — MEASURE1D `caliper` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.measure_curved_width(image, centerline, *, step=1.0, search_radius=40.0, polarity='auto', min_contrast=0.1, mask=None, include_suspect: 'bool' = False)` (実装を直接呼ぶなら `import measuring1d; measuring1d.measure_curved_width(image, centerline, *, step=1.0, search_radius=40.0, polarity='auto', min_contrast=0.1, mask=None, include_suspect: 'bool' = False)`、台帳から引くなら `opsmeasure1d.get("measure_curved_width")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

指定した中心線に沿って幅を測り、良好な断面の最小・最大幅を返す。

中心線は手で順にクリックした点列か、既知の円弧なら gen_circle_contour_xld の cs の先頭要素を渡す。
Measure width normal to a supplied centre line. Click points in traversal order or,
for a known arc, pass ``fs.vision.contour.gen_circle_contour_xld(...)["cs"][0]``.
extrema_confirmed は、全区間の良好な計測で極値を解像限界まで確認できたかを示す。
extrema_confirmed says whether full good coverage supports each extremum at the stated resolution.
smallest_visible は、検出できる変化の長さと幅の差を一組で推定する。
smallest_visible estimates a pair of detectable length along the path and width change across it.

image: 実数の 2×2 以上の画像。Real 2-D greyscale array, at least 2×2, finite at readable pixels.
centerline: 必須の (row, col) の点列。Required ordered finite N×2 array with N ≥ 2 and distinct consecutive points.
step: 有限で正の標本間隔 [px]。Finite, strictly positive arc-length spacing in pixels (at most one million intervals).
search_radius: 有限で正の探索半径 [px]。Finite, strictly positive search radius per side, including background support.
polarity: 帯の極性。Expected polarity: auto, bright or dark.
min_contrast: 入力の輝度単位で有限かつ正。Finite, strictly positive minimum centre-to-background contrast.
mask: 画像と同形の真偽値配列または None。Optional Boolean array with the image shape and True at readable pixels.
include_suspect: 要確認の幅の極値も参考として返す。Return separate diagnostic suspect extrema (default False).

輝度は全 dtype で入力単位。All dtypes use their original intensity units.
For the previous normalized uint8 threshold, multiply it by 255 when passing raw bytes.
曲がりでは密な点列を使う。Supply a dense polyline on bends. 左右は進行方向基準。
An eastbound path has its left edge above it. Open paths include the last
point. 閉路の始点は画像で最上・最左の頂点に固定し、末尾でも繰り返す。
A closed path starts at its topmost, then leftmost vertex and repeats that
station at the end. Neighbourhoods wrap at the seam.

戻り値 / Returns a table dict of arrays: ``distance`` (arc length from
the start), ``center``, ``left``, ``right`` (N×2, in traversal direction),
``width`` in pixels, ``quality`` (0–1, contrast and edge balance),
``blur_sigma`` (effective Gaussian spread in pixels), ``status``
(``good``, ``suspect`` or ``missing``), ``valid`` (a width is available)
and ``reason`` (uint8). ``standard_error`` estimates one standard deviation
of width error in pixels, including sampling and the loss of precision
when two blurred edges overlap. It is NaN when it cannot be estimated.
standard_error は標本化と縁の重なりを含む幅の標準誤差 [px]。推定不能なら NaN。
要確認の幅と両縁も返し、欠測では NaN、品質は 0。
Suspect rows retain both edges and the width. Missing rows have NaN edges,
width and blur, zero quality and False validity.
理由 / Reason codes:
0 good (良好), 1 no edge (縁なし), 2 near neighbour or hidden side (近接・片側遮蔽),
3 hidden (マスクで欠測), 4 border (画面端), 5 direction (方向),
6 edge discontinuity (縁の不連続), 7 blur-limited (ぼけと雑音で縁が不確か),
8 persistent interior dip (内部の谷), 9 shading (照明むら), 10 crossing (交差),
11 tight bend (急曲がり).
``narrowest`` and ``widest`` contain index, distance, center and width of
the first occurrence of each extreme among good stations, or None.
By default only good widths are eligible. 良好な断面の最小・最大幅を返す。
With ``include_suspect=True``, ``suspect_extrema`` gives the raw extrema of
suspect rows for inspection. 要確認行の参考極値は別に返す。

``extrema_confirmed`` defaults to False for ``narrowest`` and ``widest``.
True means the image supports that extremum up to the paired detection limit
in ``smallest_visible``. A narrower or wider change of at least that length
and depth would be expected to show with at least 95% probability under
the measurement model. Smaller features can be missed even when confirmed.
確認済みでも、長さと深さの検出限界に満たない変化は見落としうる。
Confirmation requires full good coverage, including between stations and
across a closed seam, with no affected mask, skipped stretch or suspect
station. The requested step must be at most the shortest visible length.
閉路の継ぎ目を含む全区間に良好な断面が必要。標本間隔が検出限界の長さを超えると確認しない。

``smallest_visible`` gives ``length_px`` along the line and ``width_change_px``
across it, as a pair estimated from image noise, blur, step and the least
favourable good station. With a coarser step the pair describes the limit
at a resolving step and ``op_run`` reports the coarse spacing. It is None
if the good stations cannot supply a finite estimate. The estimate uses
Gaussian blur and image noise, with a raised-cosine width change as the
reference shape. 標本化を含むガウスぼけと雑音を仮定し、余弦形の
幅変化について長さと幅の差 [px] を組で返す。推定できない場合は None。

両縁とその外側の地が必要。既知の遮蔽には mask を使い、複数の帯では
極性と中心線を指定する。Both edges and exterior background must be visible.
Use a mask for known occlusions, and supply the polarity and centre line
for multiple bands. 画像の雑音と固定間隔の近隣断面から証拠を比較する。
Evidence is compared to image noise across fixed-pitch neighbouring sections.
急変の周囲には画素補間、ぼけ、雑音に応じた警戒区間を設ける。
Edge jumps mark nearby scans as suspect over a footprint set by sampling,
blur and noise. A section is suspect where the local bend radius, estimated
at the scale of the measured half-width, is below that half-width.
A normal reaching the opposite branch of a closed band also makes the section suspect.
局所の曲率半径が測定幅の半分未満の断面と、閉路の対岸を横切る断面は要確認とする。
A Gaussian band fit can correct widths where the profile supports the model.
ぼけの推定には画素の標本化も含む。The effective blur estimate includes sampling.

接触・遮蔽・照明が単独の帯に見える場合は幅に偏りが残る。
Touching bands, occlusions and lighting can produce the same profile as
one band. Use a centreline close to the middle of the target. Widths
below about three effective blur sigmas are suspect even after correction.
Blur and noise can also leave a wider band's edges uncertain.

``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
``reasons`` lists why an answer is undecided and is empty when nothing is left open.
``fullseye.explain_result(result, lang="en")`` puts it into words.

## 詳しい使い方ガイド

- [subpixel_measuring ファミリ ガイド](../guides/subpixel_measuring.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [example_curved_width](../../../../examples/example_curved_width.py) — `py -3.11 examples/example_curved_width.py`

## 型が繋がる次の op(`table` を入力に取れる)

[table_px_to_mm](../scale/table_px_to_mm.md)

## 同カテゴリ(`caliper`)

[gen_measure_rectangle2](gen_measure_rectangle2.md) · [gen_measure_arc](gen_measure_arc.md) · [translate_measure](translate_measure.md) · [measure_pos](measure_pos.md) · [measure_pairs](measure_pairs.md) · [fuzzy_measure_pairing](fuzzy_measure_pairing.md)

---
*Provenance: measuring1d.py — MEASURE1D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
