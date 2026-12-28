---
op: apply_metrology_model_select
dim: measure1d
category: apply
in: metrologymodel × image2d
out: table
gpu: なし
examples: [example_metrology_select]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.10  # fullseye lib version this note was generated for
---

# apply_metrology_model_select — MEASURE1D `apply` op

- **データ種**: `metrologymodel × image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.apply_metrology_model_select(model, image, measure_length=6.0, sigma=1.0, threshold=0.05, *, transition='all', select='nearest', angle_range=None, exclude_mask=None, outlier_tolerance=None) -> 'list'` (実装を直接呼ぶなら `import metrology; metrology.apply_metrology_model_select(model, image, measure_length=6.0, sigma=1.0, threshold=0.05, *, transition='all', select='nearest', angle_range=None, exclude_mask=None, outlier_tolerance=None) -> 'list'`、台帳から引くなら `opsmeasure1d.get("apply_metrology_model_select")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

極性・位置・可視範囲で計測エッジを選び、採否の根拠を返す。

Select metrology edges by polarity, position and visibility, and report the decisions.

- ``model``: 計測モデル。 ``image``: 有限の実数グレー画像。
  A metrology model and a nonempty, finite, real 2-D grey image.
- ``measure_length``: 正の探索半幅 [px]。 ``sigma``: 平滑化 σ [px]、0 は平滑化なし。
  ``threshold``: 最小絶対振幅 [グレー値]。 Positive search half-width, nonnegative
  Gaussian sigma (zero disables smoothing), and nonnegative absolute grey contrast.
- ``transition``: ``all`` / ``positive``（暗から明）/ ``negative``（明から暗）。
  Positive means dark to light along the outward normal, or along
  ``(-Δcol, Δrow)`` for a line in (row, col) order. Reversing endpoints flips polarity.
- ``select``: ``first`` / ``last`` は法線上の順、``strongest`` は絶対振幅、
  ``nearest``（既定、``None`` も同じ）は参照点からの絶対距離。同点は先頭。
  First/last order runs from negative to positive normal offset. Strongest uses
  absolute amplitude and nearest uses absolute offset. Ties go to the first.
  The default is nearest, and None also selects nearest.
- ``angle_range``: (開始角, 正の角度幅) [rad]。全周まで指定可能。各円・楕円に適用。
  A (start, positive extent up to 2π) pair in radians, applied to each circle and ellipse.
  Lines and rectangles in the same model use their full probe sets. A nonempty model
  with no circle or ellipse cannot use this option.
  同じモデルの直線と矩形では全測定線を使う。非空モデルに円も楕円もなければ指定不可。
  Start inclusive, end exclusive, wraps across zero. Angles follow the
  circle from +col towards +row, or the ellipse's local parametric angle from +ra towards +rb.
- ``exclude_mask``: 画像と同じ形の真偽値配列。True の参照点と候補を除外。
  有効標本のみで平滑化を正規化し、補間・平滑化・勾配・振幅の支持域がマスクに触れる候補を捨てる。
  Image-shaped boolean mask. True excludes a probe by its reference pixel
  or an edge by its candidate pixel (nearest pixel, halves rounded up).
  Smoothing is normalized over valid samples. Reject candidates whose bilinear,
  smoothing, gradient, or amplitude support touches the mask.
  Nearest skips a probe if a masked sample or a masked peak that passes the contrast
  and polarity filters is closer than the selected edge.
  採用候補より近い位置に無効標本、または振幅・極性条件を満たすマスク上のピークがあれば
  nearest はその測定線を捨てる。
- ``outlier_tolerance``: 正の許容距離 [px]、省略時は除外なし。
  Positive pixel distance to the first fit. Drop points beyond it and refit once.
  Uses radial distance for an ellipse, perpendicular distance to the line,
  and distance to the circle or finite rectangle outline. A biased first fit
  can reject real edges. A rectangle needs points on all sides after clipping.

各結果の ``params`` はフィット形状。座標・半径・半軸長・半辺長は px。
In each result, ``params`` describes the fitted geometry. Coordinates, radii, semiaxes
and half-side lengths are in px.

- Line / 直線: ``row1,col1,row2,col2,angle_deg``。端点は採用点の射影範囲、角度は度。
  Endpoints are the extreme projections of the accepted points and angle_deg is in degrees.
  ``visible_span_px`` (result field / 結果のフィールド) is their separation, or None on failure.
  It describes visible coverage and can be shorter than the part. 隠れた端は復元しない。
- Circle / 円: ``row,col,radius``。中心と半径。 Centre and radius.
- Ellipse / 楕円: ``row,col,phi,ra,rb``。中心、長軸の向き、半軸長 (ra >= rb)。
  Centre, major-axis orientation and semiaxes (ra >= rb).
- Rectangle / 矩形: ``row,col,phi,l1,l2``。中心、長辺の向き、半辺長 (l1 >= l2)。
  Centre, long-side orientation and half-side lengths (l1 >= l2). Each side needs support.

角度は +col から +row へ増加し、phi は rad。rms はフィット残差 [px]。
Angles increase from +col towards +row, with phi in rad. RMS is the fit residual in px.
``edge_points`` and ``centroid`` are in (row, col) px. ``amplitudes`` are signed and
``score`` is their mean absolute value, both in raw grey levels.
採用点と重心は (行, 列) [px]、振幅と平均絶対振幅 score は生のグレー値。

``used_sample_indices`` は採用点の標本番号、``dropped_points`` は棄却記録。
``used_sample_indices`` indexes the accepted probes. Each ``dropped_points`` record has
``sample_index``, ``reference``, ``point``, ``amplitude`` and ``reason``. An unmeasured
probe has None for point and amplitude. Reasons are ``outside_angle_range``,
``excluded_mask``, ``masked_nearer_edge``, ``no_edge``, ``below_threshold``, ``wrong_transition``,
``not_selected`` and ``outlier`` (includes ``residual`` in px).

``ambiguity_share`` は走査した測定線のうち、閾値・極性を満たし振幅が同程度の候補対がある割合。
``second_candidate_distance_px`` はその間隔の中央値 [px]。該当なしは None。
``ambiguity_share`` is the fraction of scanned probes with a pair of eligible candidates
whose weaker contrast is at least half the stronger one. A probe rejected by angle or
reference mask is outside the denominator. An empty scan has share zero.
``second_candidate_distance_px`` is the median separation in px, or None. It uses the
closest similar rival to the selected edge when present, otherwise the strongest similar pair.
A small RMS measures agreement with the chosen edge and can occur on the wrong rim.
RMS が小さくても別の縁を選んでいる場合がある。

エッジ間隔が平滑化 sigma の約4倍未満では、ピークがずれたり融合したりする。
Edges closer than about four times the smoothing sigma can bias or merge peaks.
``edge_resolution`` reports sigma_px, caution_below_sigma_ratio, and the closest resolved
candidate gap in px (closest_candidate_gap_px, or None). A merged edge can hide a rival.
Optical blur, sampling and contrast also affect resolution, including at sigma=0.
分離できない候補は報告できず、sigma=0 でも光学ぼけ・標本間隔・コントラストの影響を受ける。
Very large local intensity ranges can exceed float64 contrast precision after integer centring.
整数の局所オフセットを除去しても、局所ダイナミックレンジが大きい場合は float64 の精度に制約される。
不正入力は ValueError、フィット失敗は params=None と error。
Invalid inputs raise ValueError. Fit failures return params=None, rms=inf and error.
If the first fit fails, no residual clipping is attempted.

例 / Example:
    See ``examples/example_metrology_select.py`` for a circle with a hidden arc.

## 詳しい使い方ガイド

- [subpixel_measuring ファミリ ガイド](../guides/subpixel_measuring.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [example_metrology_select](../../../../examples/example_metrology_select.py) — `py -3.11 examples/example_metrology_select.py`

## 型が繋がる次の op(`table` を入力に取れる)

[table_px_to_mm](../scale/table_px_to_mm.md)

## 同カテゴリ(`apply`)

[align_metrology_model](align_metrology_model.md) · [apply_metrology_model](apply_metrology_model.md)

---
*Provenance: metrology.py — MEASURE1D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
