# mtf_diffraction — 回折限界の MTF / Diffraction-limited MTF

op: `optics.mtf_diffraction` · 例 2 本 / 2 examples

円い瞳・収差なし・インコヒーレントの照明の MTF(閉じた式)。返り値は `(samples, 2)` の配列で、列 0 が空間周波数(本/mm、0 から遮断周波数まで)、列 1 が MTF。

## 遮断周波数と、その半分での値 / Cutoff frequency and the value at half of it

やりたいこと: 遮断周波数と、その半分での値。`mtf_diffraction` を使う走る例(コピーしてそのまま動く)。
Task: Cutoff frequency and the value at half of it with `mtf_diffraction` (runnable as is).

```python
import math
import optics as O

lam_um, N = 0.55, 5.6
c = O.mtf_diffraction(f_number=N, wavelength_um=lam_um, samples=65)
cutoff = 1.0 / (lam_um * 1e-3 * N)                  # 真値: ν_c = 1/(λN)、本/mm
half = (2.0 / math.pi) * (math.pi / 3.0 - math.sqrt(3.0) / 4.0)    # 真値: x = 0.5 で 0.3910
print(round(c[-1, 0], 1), round(c[32, 1], 4))       # 324.7 0.391
assert abs(c[-1, 0] - cutoff) < 1e-9 and abs(c[-1, 1]) < 1e-12 and c[0, 1] == 1.0
assert abs(c[32, 0] - cutoff / 2) < 1e-9 and abs(c[32, 1] - half) < 1e-12
```

## 絞ると遮断周波数が下がる / Stopping down lowers the cutoff

やりたいこと: 絞ると遮断周波数が下がる。`mtf_diffraction` を使う走る例(コピーしてそのまま動く)。
Task: Stopping down lowers the cutoff with `mtf_diffraction` (runnable as is).

```python
import optics as O

a = O.mtf_diffraction(f_number=4.0, wavelength_um=0.55, samples=33)
b = O.mtf_diffraction(f_number=16.0, wavelength_um=0.55, samples=33)
# 真値: ν_c は F 値に反比例するので、F4 → F16 で 1/4
assert abs(b[-1, 0] / a[-1, 0] - 0.25) < 1e-12
```

## 関連 / Related

- [depth_of_field](depth_of_field.md)
- [relative_illumination](relative_illumination.md)
