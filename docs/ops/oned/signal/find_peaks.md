---
op: find_peaks
dim: oned
category: signal
in: signal
out: indices
gpu: なし
examples: [poc_multibeam_bathymetry, poc_tree_ring_dendro, poc_web_roll_periodicity, type_connectivity_tour]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# find_peaks — ONED `signal` op

- **データ種**: `signal` → `indices`
- **呼び出し**: `import fullseye as fs; fs.ledger.find_peaks(x, height=None, distance=None)` (実装を直接呼ぶなら `import dsp; dsp.find_peaks(x, height=None, distance=None)`、台帳から引くなら `ops1d.get("find_peaks")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Peak indices (scipy.signal.find_peaks) — impacts / defect echoes.

Empty input (``x`` with 0 elements) raises ``ValueError``.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_multibeam_bathymetry](../../../../examples/poc_multibeam_bathymetry.py) — `py -3.11 examples/poc_multibeam_bathymetry.py`
- [poc_tree_ring_dendro](../../../../examples/poc_tree_ring_dendro.py) — `py -3.11 examples/poc_tree_ring_dendro.py`
- [poc_web_roll_periodicity](../../../../examples/poc_web_roll_periodicity.py) — `py -3.11 examples/poc_web_roll_periodicity.py`
- [type_connectivity_tour](../../../../examples/type_connectivity_tour.py) — `py -3.11 examples/type_connectivity_tour.py`

## 型が繋がる次の op(`indices` を入力に取れる)

[peak_subbin](peak_subbin.md)

## 同カテゴリ(`signal`)

[lowpass](lowpass.md) · [highpass](highpass.md) · [bandpass](bandpass.md) · [envelope](envelope.md) · [rms](rms.md) · [local_std](local_std.md) · [quantize](quantize.md) · [companding_mu_law](companding_mu_law.md)

---
*Provenance: dsp.py — ONED operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
