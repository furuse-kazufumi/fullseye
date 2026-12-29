---
op: funct_1d_to_pairs
dim: oned
category: function
in: signal
out: pairs
halcon: funct_1d_to_pairs
gpu: なし
examples: [signal_funct1d]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.2  # fullseye lib version this note was generated for
---

# funct_1d_to_pairs — ONED `function` op

- **データ種**: `signal` → `pairs`
- **呼び出し**: `import fullseye as fs; fs.ledger.funct_1d_to_pairs(y)` (実装を直接呼ぶなら `import funct1d; funct1d.funct_1d_to_pairs(y)`、台帳から引くなら `ops1d.get("funct_1d_to_pairs")`)
- **HALCON 相当**: `funct_1d_to_pairs`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

The function as explicit ``(x, y)`` pairs (HALCON ``funct_1d_to_pairs``).

:param y: 1-D function (may be empty).
:returns: ``(n, 2)`` float64 array, column 0 the index grid ``0..n-1``,
    column 1 the y-values.
:raises ValueError: non-1-D / NaN / Inf input.

Empty input (``y`` with 0 elements) returns an empty result (reason: a 1-D function with 0 samples is a valid function (as in HALCON's funct_1d), and empty functions flow through chains of function ops).

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [signal_funct1d](../../../../examples/signal_funct1d.py) — `py -3.11 examples/signal_funct1d.py`

## 型が繋がる次の op(`pairs` を入力に取れる)

[signal_level_intervals](../signal/signal_level_intervals.md) · [waveform_edges](../analog/waveform_edges.md) · [waveform_envelope_check](../analog/waveform_envelope_check.md) · [scale_sensor_signal](../analog/scale_sensor_signal.md) · [align_signals](../analog/align_signals.md) · [whiten_by_psd](../matched/whiten_by_psd.md) · [chirp_mass_from_track](../matched/chirp_mass_from_track.md) · [matched_filter_snr](../matched/matched_filter_snr.md)

## 同カテゴリ(`function`)

[create_funct_1d_array](create_funct_1d_array.md) · [create_funct_1d_pairs](create_funct_1d_pairs.md) · [smooth_funct_1d_gauss](smooth_funct_1d_gauss.md) · [smooth_funct_1d_mean](smooth_funct_1d_mean.md) · [derivate_funct_1d](derivate_funct_1d.md) · [integrate_funct_1d](integrate_funct_1d.md) · [zero_crossings_funct_1d](zero_crossings_funct_1d.md) · [local_min_max_funct_1d](local_min_max_funct_1d.md)

---
*Provenance: funct1d.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
