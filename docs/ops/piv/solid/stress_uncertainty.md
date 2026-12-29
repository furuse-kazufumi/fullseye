---
op: stress_uncertainty
dim: piv
category: solid
in: images × images × images
out: table
gpu: なし
examples: [poc_dic_stress]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# stress_uncertainty — PIV `solid` op

- **データ種**: `images × images × images` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.stress_uncertainty(no_load_sx_pa, no_load_sy_pa, no_load_txy_pa, coverage=0.95, *, region=None)` (実装を直接呼ぶなら `import dic; dic.stress_uncertainty(no_load_sx_pa, no_load_sy_pa, no_load_txy_pa, coverage=0.95, *, region=None)`、台帳から引くなら `opspiv.get("stress_uncertainty")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

無荷重写真対から、応力成分ごとの誤差半幅 [MPa] を求める。

Capture at least two independent no-load exposures with the same optics,
illumination, texture, processing windows and representative rigid motion
as the loaded exposures. Run the same displacement, strain and stress
pipeline. Supply its signed sx, sy and txy maps in Pa, as matching H×W
arrays for one pair or N×H×W stacks for multiple pairs. Set invalid points
(including yield flags) to NaN. The optional binary region chooses the
calibration pixels in reference coordinates, preferably an interior area.

Returns half_width_mpa, a scalar per component, from the empirical quantile
of absolute apparent stress about the known no-load change of zero.
The rank is ceil(sample_count * coverage). Missing points count against
coverage, yielding NaN if there are too many. The result includes
valid_fraction per component, sample_count across pairs and pixels, and
explanatory notes. Empty inputs, shape mismatches or coverage outside
(0, 1) raise ValueError.

These are pooled repeatability estimates. Pixels share windows and their
errors are correlated. A width can under-cover near edges or sharp strain
gradients, and cannot account for a change in magnification, temperature
or lighting between calibration and measurement.

無荷重のまま本測定と同様に部品を動かして撮影し、同じ処理で sx・sy・txy
[Pa] を求める。欠測・降伏超過を NaN とし、真値ゼロからの絶対誤差を
領域・写真対で集め、成分ごとに半幅 [MPa] を返す。縁や急なひずみ勾配では
被覆が下がり得る。倍率・温度・照明が変わる影響はこの半幅に含まれない。

## 詳しい使い方ガイド

- [piv_displacement ファミリ ガイド](../guides/piv_displacement.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_dic_stress](../../../../examples/poc_dic_stress.py) — `py -3.11 examples/poc_dic_stress.py`

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`solid`)

[dic_displacement](dic_displacement.md) · [strain_from_displacement](strain_from_displacement.md) · [stress_from_strain](stress_from_strain.md) · [correlation_quality](correlation_quality.md) · [speckle_quality](speckle_quality.md)

---
*Provenance: dic.py — PIV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
