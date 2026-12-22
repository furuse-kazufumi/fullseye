# mtf_diffraction — 回折限界の MTF(閉形式) / Diffraction-limited MTF of a circular pupil (closed form)

op: `optics.mtf_diffraction` · 例 2 本 / 2 examples

`MTF(x) = (2/π)(arccos x − x√(1 − x²))`、`x = ν/ν_c`、遮断周波数 `ν_c = 1/(λN)`。返り値 `(samples, 2)`: 列 0 は空間周波数(本/mm、0 から遮断まで)、列 1 は MTF。インコヒーレント照明、円い瞳、収差・焦点ずれ・検出器を含まない。/ Incoherent, circular pupil, no aberration and no detector.

## 遮断周波数と半分の周波数の 0.391 / The cutoff and 0.391 at half the cutoff

やりたいこと: λ = 0.55 µm・F5.6 の遮断周波数が 1/(λN) ≒ 324.7 本/mm、その半分で MTF が 0.391 になる事を確かめる。
Task: Check the cutoff 1/(λN) ≈ 324.7 cycles/mm at λ = 0.55 µm, f/5.6 and MTF = 0.391 at half of it.

```python
import numpy as np
import optics

lam, N = 0.55, 5.6
m = optics.mtf_diffraction(f_number=N, wavelength_um=lam, samples=65)
cutoff = 1.0 / (lam * 1e-3 * N)                      # 本/mm(λ を mm に)/ cycles per mm
print(m[-1, 0], cutoff, m[32])                       # 324.68, MTF(ν_c/2) = 0.391
assert m.shape == (65, 2)
assert abs(m[-1, 0] - cutoff) < 1e-9 and m[-1, 1] < 1e-12 and m[0, 1] == 1.0
half = (2 / np.pi) * (np.pi / 3 - np.sqrt(3) / 4)    # 真値 0.3910022 / ground truth
assert abs(m[32, 0] - cutoff / 2) < 1e-9 and abs(m[32, 1] - half) < 1e-12
```

## 曲線全体を独立に計算した閉形式と比べる / Compare the whole curve with the closed form computed separately

やりたいこと: F8 の曲線全体を、自分で書いた (2/π)(arccos x − x√(1 − x²)) と比べ、単調に下がる事も確かめる。
Task: Compare the whole f/8 curve with (2/π)(arccos x − x√(1 − x²)) written out separately, and check it falls monotonically.

```python
import numpy as np
import optics

m = optics.mtf_diffraction(f_number=8.0, wavelength_um=0.55, samples=101)
x = m[:, 0] / (1.0 / (0.55e-3 * 8.0))                # 遮断で規格化 / normalised to the cutoff
truth = (2 / np.pi) * (np.arccos(x) - x * np.sqrt(np.clip(1 - x * x, 0, None)))
print(m[50], truth[50])
assert m.shape == (101, 2)
assert np.abs(m[:, 1] - truth).max() < 1e-12
assert (np.diff(m[:, 1]) < 0).sum() == 100           # 単調減少 / strictly decreasing
```

## 関連 / Related

- [through_focus_mtf](through_focus_mtf.md)
- [airy_pattern](airy_pattern.md)
