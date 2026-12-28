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
version: 1.3.11  # fullseye lib version this note was generated for
---

# measure_curved_width — MEASURE1D `caliper` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.measure_curved_width(image, centerline=None, *, step=1.0, search_radius=40.0, polarity='auto', min_contrast=0.1, mask=None, include_suspect: 'bool' = False)` (実装を直接呼ぶなら `import measuring1d; measuring1d.measure_curved_width(image, centerline=None, *, step=1.0, search_radius=40.0, polarity='auto', min_contrast=0.1, mask=None, include_suspect: 'bool' = False)`、台帳から引くなら `opsmeasure1d.get("measure_curved_width")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

曲線の法線ごとに両縁、幅、品質、最小値と最大値を返す。

Measure both edges and the width normal to an ordered centre line, in pixels.

image: 実数の 2×2 以上の画像。Real 2-D greyscale array, at least 2×2, finite at readable pixels.
centerline: (row, col) の点列または None。Finite N×2 (row, col) array with N ≥ 2 and distinct consecutive points.
step: 有限で正の標本間隔 [px]。Finite, strictly positive arc-length spacing in pixels (at most one million intervals).
search_radius: 有限で正の探索半径 [px]。Finite, strictly positive search radius per side, including background support.
polarity: 帯の極性。Expected polarity: auto, bright or dark.
min_contrast: 入力の輝度単位で有限かつ正。Finite, strictly positive minimum centre-to-background contrast.
mask: 画像と同形の真偽値配列または None。Optional Boolean array with the image shape and True at readable pixels.
include_suspect: 要確認の幅の極値も参考として返す。Return separate diagnostic suspect extrema (default False).

輝度は全 dtype で入力単位。All dtypes use their original intensity units.
For the previous normalized uint8 threshold, multiply it by 255 when passing raw bytes.
曲がりでは密な点列を使う。Supply a dense polyline on bends. With None,
trace a single thresholded band (auto polarity chooses the minority class)
and verify the fitted direction against both edges. 左右は進行方向基準。
An eastbound path has its left edge above it. Open paths include the last
point. 閉路の始点は画像で最上・最左の頂点に固定し、末尾でも繰り返す。
A closed path starts at its topmost, then leftmost vertex and repeats that
station at the end. Neighbourhoods wrap at the seam.

戻り値 / Returns a table dict of arrays: ``distance`` (arc length from
the start), ``center``, ``left``, ``right`` (N×2, in traversal direction),
``width`` in pixels, ``quality`` (0–1, contrast and edge balance),
``blur_sigma`` (effective Gaussian spread in pixels), ``status``
(``good``, ``suspect`` or ``missing``), ``valid`` (a width is available)
and ``reason`` (uint8). 要確認の幅と両縁も返し、欠測では NaN、品質は 0。
Suspect rows retain both edges and the width. Missing rows have NaN edges,
width and blur, zero quality and False validity.
理由 / Reason codes:
0 good (良好), 1 no edge (縁なし), 2 near neighbour or hidden side (近接・片側遮蔽),
3 hidden (マスクで欠測), 4 border (画面端), 5 direction (方向・端面),
6 edge discontinuity (縁の不連続), 7 blur-limited (ぼけと雑音で縁が不確か),
8 persistent interior dip (内部の谷), 9 shading (照明むら), 10 crossing (交差),
11 tight closed bend (閉路の急曲がり).
``narrowest`` and ``widest`` contain index, distance, center and width of
the first supported extremum, or None. 既定では良好な幅だけを使う。
By default only good widths are eligible. An eligible row must be in a
continuous run of good rows spanning at least 2 px of arc length with
a width range of at most 1 px. 良好な断面が弧長 2 px 以上連続し、
区間内の幅の差が 1 px 以下のときだけ極値を採用する。
``extrema_uncertain`` has Boolean entries for ``narrowest`` and ``widest``.
A flag means an excluded width could exceed the corresponding supported
extremum within the 1 px width tolerance, or all observed widths lack
support. 要確認・支持不足の幅が極値を更新しうるときに通知する。
With ``include_suspect=True``, ``suspect_extrema`` gives the raw extrema of
suspect rows for inspection. 要確認行の参考極値は別に返す。
自動追跡に失敗すると空の表を返す。
Automatic tracing returns an empty table if there is no single usable path.

両縁とその外側の地が必要。既知の遮蔽には mask を使い、複数の帯では
極性と中心線を指定する。Both edges and exterior background must be visible.
Use a mask for known occlusions, and supply the polarity and centre line
for multiple bands. 画像の雑音と固定間隔の近隣断面から証拠を比較する。
Evidence is compared to image noise across fixed-pitch neighbouring sections.
急変の周囲には画素補間、ぼけ、雑音に応じた警戒区間を設ける。
Edge jumps mark nearby scans as suspect over a footprint set by sampling,
blur and noise. A normal that folds or enters the opposite side of a
closed band makes the section suspect. 閉路の対岸を横切る断面は要確認とする。
A Gaussian band fit can correct widths where the profile supports the model.
ぼけの推定には画素の標本化も含む。The effective blur estimate includes sampling.
自動追跡では端面付近を欠測にする。Automatic tracing
flags tips where end caps can mimic side edges.

接触・遮蔽・照明が単独の帯に見える場合は幅に偏りが残る。
Touching bands, occlusions and lighting can produce the same profile as
one band. Use a centreline close to the middle of the target. Widths
below about three effective blur sigmas are suspect even after correction.
Blur and noise can also leave a wider band's edges uncertain.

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
