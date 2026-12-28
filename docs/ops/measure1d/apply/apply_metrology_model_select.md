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
- **呼び出し**: `import fullseye as fs; fs.ledger.apply_metrology_model_select(model, image, measure_length=6.0, sigma=1.0, threshold=0.05, *, transition='all', select=None, angle_range=None, exclude_mask=None, outlier_tolerance=None) -> 'list'` (実装を直接呼ぶなら `import metrology; metrology.apply_metrology_model_select(model, image, measure_length=6.0, sigma=1.0, threshold=0.05, *, transition='all', select=None, angle_range=None, exclude_mask=None, outlier_tolerance=None) -> 'list'`、台帳から引くなら `opsmeasure1d.get("apply_metrology_model_select")`)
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
  ``nearest`` は参照点からの絶対距離。同点は先頭。``None`` は従来法を使い、
  極性またはマスク指定時は ``strongest`` を使う。
  First/last order runs from negative to positive normal offset. Strongest uses
  absolute amplitude and nearest uses absolute offset. Ties go to the first.
  With None use the legacy peak, or strongest when polarity or a mask is specified.
- ``angle_range``: 円・楕円のみ。 (開始角, 正の角度幅) [rad]。全周まで指定可能。
  Circle/ellipse only, (start, positive extent up to 2π) in radians.
  Start inclusive, end exclusive, wraps across zero. Angles follow the
  circle from +col towards +row, or the ellipse's local parametric angle from +ra towards +rb.
- ``exclude_mask``: 画像と同じ形の真偽値配列。True の参照点・候補を除外。
  Image-shaped boolean mask. True excludes a probe by its reference pixel
  or an edge by its candidate pixel (nearest pixel, halves rounded up).
- ``outlier_tolerance``: 正の許容距離 [px]、省略時は除外なし。
  Positive pixel distance to the first fit. Drop points beyond it and refit once.
  Uses radial distance for an ellipse, perpendicular distance to the line,
  and distance to the circle or finite rectangle outline. A biased first fit
  can reject real edges. A rectangle needs points on all sides after clipping.

戻り値は通常の結果に ``used_sample_indices`` と ``dropped_points`` を加えたリスト。
Each result has the usual ``edge_points`` and signed ``amplitudes`` passed to the fit,
plus their ``used_sample_indices`` and ``dropped_points`` records. Each record has
``sample_index``, ``reference``, ``point``, ``amplitude`` and ``reason``. An unmeasured
probe has None for point and amplitude. Reasons are ``outside_angle_range``,
``excluded_mask``, ``no_edge``, ``below_threshold``, ``wrong_transition``,
``not_selected`` and ``outlier`` (includes ``residual`` in px).
Legacy peak selection only reports the peak it found or its absence. The mask
gates positions. Smoothing can still see masked pixels, and nearby edges can merge.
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
