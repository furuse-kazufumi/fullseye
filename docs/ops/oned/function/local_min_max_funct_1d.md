---
op: local_min_max_funct_1d
dim: oned
category: function
in: signal
out: table
halcon: local_min_max_funct_1d
gpu: なし
examples: [poc_web_roll_periodicity, signal_funct1d]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# local_min_max_funct_1d — ONED `function` op

- **データ種**: `signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.local_min_max_funct_1d(y)` (実装を直接呼ぶなら `import funct1d; funct1d.local_min_max_funct_1d(y)`、台帳から引くなら `ops1d.get("local_min_max_funct_1d")`)
- **HALCON 相当**: `local_min_max_funct_1d`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Indices of strict local maxima / minima (HALCON ``local_min_max_funct_1d``).

``{"max": indices, "min": indices}`` where index ``i`` is a maximum iff
``y[i] > y[i-1] and y[i] > y[i+1]`` (mirrored for minima). Inputs shorter
than 3 samples have no interior point and return two empty arrays
(degenerate case, not an error).

Honest limitation: inequalities are **strict** — plateau extrema (equal
neighbouring samples at the top/bottom) are not reported, and the boundary
samples ``0`` and ``n-1`` are never extrema.

:param y: 1-D function (may be empty).
:returns: dict ``{"max": int array, "min": int array}``.
:raises ValueError: non-1-D / NaN / Inf input.

Empty input (``y`` with 0 elements) returns an empty result (reason: a 1-D function with 0 samples is a valid function (as in HALCON's funct_1d), and empty functions flow through chains of function ops).

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_web_roll_periodicity](../../../../examples/poc_web_roll_periodicity.py) — `py -3.11 examples/poc_web_roll_periodicity.py`
- [signal_funct1d](../../../../examples/signal_funct1d.py) — `py -3.11 examples/signal_funct1d.py`

## 型が繋がる次の op(`table` を入力に取れる)

[spectrogram_calibrated](../signal/spectrogram_calibrated.md) · [waveform_envelope_check](../analog/waveform_envelope_check.md)

## 同カテゴリ(`function`)

[create_funct_1d_array](create_funct_1d_array.md) · [create_funct_1d_pairs](create_funct_1d_pairs.md) · [smooth_funct_1d_gauss](smooth_funct_1d_gauss.md) · [smooth_funct_1d_mean](smooth_funct_1d_mean.md) · [derivate_funct_1d](derivate_funct_1d.md) · [integrate_funct_1d](integrate_funct_1d.md) · [zero_crossings_funct_1d](zero_crossings_funct_1d.md) · [abs_funct_1d](abs_funct_1d.md)

---
*Provenance: funct1d.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
