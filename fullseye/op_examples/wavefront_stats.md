# wavefront_stats — Zernike 係数から波面の RMS・PV・ストレール比 / Wavefront RMS, PV and Strehl from Zernike coefficients

op: `optics.wavefront_stats` · 例 3 本 / 3 examples

`coeffs` は `{(n, m): 係数(波長単位)}`(`match3d.fit_zernike` の返り値と同じ形、正規化しない Zernike: 焦点ずれは `2ρ² − 1`)。返り値: `rms_waves`(ピストンを除く)・`pv_waves`・`strehl`(Maréchal の近似)・`marechal_valid`(RMS ≤ 0.1 波)・`terms`・`n_max`。/ Coefficients in waves keyed by `(n, m)`; un-normalised Zernike terms.

## 焦点ずれ 0.1 波の RMS は 0.1/√3 / The RMS of 0.1 wave of defocus is 0.1/√3

やりたいこと: 焦点ずれの項 Z(2,0) = 2ρ² − 1 が 0.1 波のとき、RMS が 0.1/√3、PV が 0.2 になる事を確かめる。
Task: For 0.1 wave of the defocus term Z(2,0) = 2ρ² − 1 check RMS = 0.1/√3 and PV = 0.2.

```python
import math
import optics

r = optics.wavefront_stats({(2, 0): 0.1})
print(r["rms_waves"], 0.1 / math.sqrt(3.0), r["pv_waves"])
assert abs(r["rms_waves"] - 0.1 / math.sqrt(3.0)) / (0.1 / math.sqrt(3.0)) < 5e-4   # 真値: 瞳の上の RMS / ground truth
assert abs(r["pv_waves"] - 0.2) < 1e-9               # 2ρ² - 1 は -1 から 1 / spans -1 to 1
assert abs(r["strehl"] - math.exp(-(2 * math.pi * r["rms_waves"]) ** 2)) < 1e-12   # Maréchal
assert r["marechal_valid"]
```

## 非点収差 0.1 波の RMS は 0.1/√6 / The RMS of 0.1 wave of astigmatism is 0.1/√6

やりたいこと: 非点の項 Z(2,2) = ρ² cos2θ が 0.1 波のとき、RMS が 0.1/√6 になり、係数を倍にすると RMS も倍になる事を確かめる。
Task: For 0.1 wave of astigmatism Z(2,2) = ρ² cos2θ check RMS = 0.1/√6, and that doubling the coefficient doubles the RMS.

```python
import math
import optics

r1 = optics.wavefront_stats({(2, 2): 0.1})
r2 = optics.wavefront_stats({(2, 2): 0.2})
print(r1["rms_waves"], 0.1 / math.sqrt(6.0))
assert abs(r1["rms_waves"] - 0.1 / math.sqrt(6.0)) / (0.1 / math.sqrt(6.0)) < 5e-4
assert abs(r2["rms_waves"] - 2.0 * r1["rms_waves"]) < 1e-12   # 係数に比例 / linear in the coefficient
```

## ピストンだけなら収差 0、大きな収差は Maréchal の範囲外 / Piston alone is no aberration; a large one leaves Maréchal's range

やりたいこと: ピストン(一様な遅れ)だけの波面は RMS 0・ストレール 1 になり、RMS が 0.1 波を超えると `marechal_valid` が偽になる事を確かめる。
Task: A piston-only wavefront gives RMS 0 and Strehl 1, and above 0.1 wave RMS `marechal_valid` turns false.

```python
import math
import optics

piston = optics.wavefront_stats({(0, 0): 3.0})
assert piston["rms_waves"] < 1e-12 and abs(piston["strehl"] - 1.0) < 1e-12
big = optics.wavefront_stats({(2, 0): 0.5})          # RMS = 0.5/√3 ≒ 0.29 波 / about 0.29 waves
print(big["rms_waves"], big["marechal_valid"])
assert abs(big["rms_waves"] - 0.5 / math.sqrt(3.0)) < 1e-3
assert big["marechal_valid"] is False               # 近似が楽観的になる範囲 / Maréchal is optimistic here
```

## 関連 / Related

- [wavefront_from_opd](wavefront_from_opd.md)
- [opd_map](opd_map.md)
- [pupil_psf](pupil_psf.md)
