---
op: local_std
dim: oned
category: signal
in: signal
out: signal
gpu: なし
examples: [gallery2d_texture_freq]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# local_std — ONED `signal` op

- **データ種**: `signal` → `signal`
- **呼び出し**: `import fullseye as fs; fs.ledger.local_std(x, window=9, *, return_mask=False)` (実装を直接呼ぶなら `import dsp; dsp.local_std(x, window=9, *, return_mask=False)`、台帳から引くなら `ops1d.get("local_std")`)
- **台帳経由の戻り値**: `fullseye.ledger.local_std(...)` は**宣言 out 型 `signal` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が要るときは `fullseye.ledger.local_std.raw(...)`、または `dsp.local_std` を直接呼ぶ。
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Rolling standard deviation with reflected edge windows.

The integer window length ``n`` is rounded up to an odd number for centring.
The estimate uses sample variance (``ddof=1``) and divides the sample
standard deviation by ``c4(n)``. For independent Gaussian samples of
the same positive variance in a complete window, this estimates sigma without bias.
The exact relative standard error there is ``sqrt(1/c4(n)**2 - 1)``;
``1/sqrt(2*(n-1))`` is an approximation, not a bound.
Reflection repeats observations in the first and last ``n//2`` windows,
where neither the unbiasedness nor the stated error applies.

Returns an array the same length as ``x``. With ``return_mask=True``,
returns ``(values, reflected)``, with a Boolean mask true at every
reflected window. A window shorter than three samples or longer than
the signal after centring raises ``ValueError``.

移動窓は次の奇数長に切り上げ、端では反射する。独立で同じ分散の正規標本がそろう
窓では ``c4(n)`` 補正後の標準偏差推定量は不偏。反射窓では標本を重複して使うため、
不偏性や上記の相対標準誤差は適用できない。``return_mask=True`` で反射窓の位置も返す。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_texture_freq](../../../../examples/gallery2d_texture_freq.py) — `py -3.11 examples/gallery2d_texture_freq.py`

## 型が繋がる次の op(`signal` を入力に取れる)

[create_funct_1d_array](../function/create_funct_1d_array.md) · [create_funct_1d_pairs](../function/create_funct_1d_pairs.md) · [smooth_funct_1d_gauss](../function/smooth_funct_1d_gauss.md) · [smooth_funct_1d_mean](../function/smooth_funct_1d_mean.md) · [derivate_funct_1d](../function/derivate_funct_1d.md) · [integrate_funct_1d](../function/integrate_funct_1d.md) · [zero_crossings_funct_1d](../function/zero_crossings_funct_1d.md) · [local_min_max_funct_1d](../function/local_min_max_funct_1d.md)

## 同カテゴリ(`signal`)

[lowpass](lowpass.md) · [highpass](highpass.md) · [bandpass](bandpass.md) · [envelope](envelope.md) · [rms](rms.md) · [quantize](quantize.md) · [companding_mu_law](companding_mu_law.md) · [resample](resample.md)

---
*Provenance: dsp.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
