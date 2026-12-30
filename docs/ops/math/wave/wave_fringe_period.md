---
op: wave_fringe_period
dim: math
category: wave
in: image2d
out: measurement
gpu: なし
examples: [poc_beats_fringes_and_screens, wave_dominant_frequency_grating]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# wave_fringe_period — MATH `wave` op

- **データ種**: `image2d` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.wave_fringe_period(image, axis=1)` (実装を直接呼ぶなら `import mathops; mathops.wave_fringe_period(image, axis=1)`、台帳から引くなら `opsmath.get("wave_fringe_period")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Axis-aligned fringe period in pixels. For oblique fringes use ``wave_dominant_frequency``.

Use ``axis=1`` for vertical fringes (average rows, measure along columns)
or ``axis=0`` for horizontal fringes (average columns, measure along rows).
The average can cancel an oblique grating and leave noise or shading as the
strongest peak. For oblique or unknown directions, use the 2-D estimator
:func:`wave_dominant_frequency` and read ``period_px`` and ``angle_deg``.
The 1-D method removes the profile mean and interpolates the FFT peak with
a parabola in the log spectrum.
When projection strongly reduces the fringe contrast, a 2-D cross-check
warns if it finds a well-resolved, off-axis peak at a different period.
The returned period still comes from the 1-D profile. The check is a
heuristic, so use the 2-D estimator directly for unknown directions.

軸に平行な縞専用。縦縞は ``axis=1``、横縞は ``axis=0``。斜めの縞は平均で打ち消され、
むらやノイズの周期を拾うことがある。斜めや向きが不明な場合は 2-D の
``wave_dominant_frequency`` の ``period_px`` と ``angle_deg`` を読む。
投影でコントラストが大きく落ち、2-D の軸外ピークが異なる周期を示すと警告する。
戻り値は従来の 1-D 周期。向きが不明なら 2-D 推定を直接使う。

Returns a ``measurement``: the period in pixels.

**Raises** ``ValueError``: not a 2-D array; fewer than 8 samples along *axis*;
non-finite values; a profile with no variation (a flat image has no period).

Empty input (``image`` with 0 elements) raises ``ValueError``.

## ファミリ共通の入力契約(fail-closed)

mathops の全 op は入力を検証してから計算する(黙って通さない):

- **complex 入力は `ValueError`** — float64 への強制変換は虚部を黙って捨てる(numpy は ComplexWarning だけ出して「もっともらしく間違った」実数を返す)。`.real`/`.imag`/`abs()` を明示するか、複素対応の complexops を使う。
- **masked array(masked 要素あり)は `ValueError`** — マスクを剥がして下の生値を使う暗黙変換を拒否。埋める/落とすを明示する。
- **NaN/Inf は全入力で `ValueError`**(件数を明示して拒否 — 結果全体に伝播するため)。
- **形状は厳格**: 1-D と 2-D を暗黙昇格・ブロードキャストしない(vector 枠に matrix、matrix 枠に vector は `ValueError`。reshape を明示する)。
- **サイズ上限**: 行列を取る op と `stat_histogram` の bins は `mathops.MAX_ELEMENTS`(2^26 ≈ 6700 万要素)超で `ValueError`。

## 詳しい使い方ガイド

- [math_metrology ファミリ ガイド](../guides/math_metrology.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_beats_fringes_and_screens](../../../../examples/poc_beats_fringes_and_screens.py) — `py -3.11 examples/poc_beats_fringes_and_screens.py`
- [wave_dominant_frequency_grating](../../../../examples/wave_dominant_frequency_grating.py) — `py -3.11 examples/wave_dominant_frequency_grating.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

—

## 同カテゴリ(`wave`)

[wave_membrane_mode](wave_membrane_mode.md) · [wave_mode_frequencies](wave_mode_frequencies.md) · [wave_nodal_lines](wave_nodal_lines.md) · [wave_two_slit](wave_two_slit.md) · [wave_dominant_frequency](wave_dominant_frequency.md) · [wave_grating_orders](wave_grating_orders.md)

---
*Provenance: mathops.py — MATH operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
