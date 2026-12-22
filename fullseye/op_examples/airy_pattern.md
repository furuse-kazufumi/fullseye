# airy_pattern — 回折限界の点像(Airy パターン) / Diffraction-limited PSF of a circular pupil (Airy pattern)

op: `optics.airy_pattern` · 例 2 本 / 2 examples

`I(r) = [2 J1(v)/v]²`、`v = π r/(λ N)`。`size × size` の格子(奇数なら中心が画素の上)、`pixel_pitch_um` の間隔、中心の値は解析的に 1。/ Sampled on a `size × size` grid at `pixel_pitch_um`; peak normalised analytically to 1.

## 第 1 暗輪は 1.22 λN / The first dark ring is at 1.22 λN

やりたいこと: λ = 0.55 µm・F5.6 の Airy パターンの第 1 暗輪の半径が 1.2197·λ·N(約 3.757 µm)になる事を、0.01 µm 間隔の格子で確かめる。
Task: Check the first dark ring of the λ = 0.55 µm, f/5.6 Airy pattern sits at 1.2197·λ·N (about 3.757 µm) on a 0.01 µm grid.

```python
import numpy as np
import optics

lam, N, pitch = 0.55, 5.6, 0.01
a = optics.airy_pattern(size=801, wavelength_um=lam, f_number=N, pixel_pitch_um=pitch)
c = 400                                              # 奇数の格子の中心 / centre of the odd grid
profile = a[c, c:]                                   # 中心から右への断面 / radial cut
r = np.arange(profile.size) * pitch
k = int(np.argmin(profile[: int(1.6 * lam * N / pitch)]))   # 第 1 暗輪の探索範囲 / search up to 1.6 λN
print(r[k], 1.2197 * lam * N)                        # 3.760 µm と 3.757 µm
assert a[c, c] == 1.0                                # 中心は解析的に 1 / analytic peak
assert abs(r[k] - 1.2197 * lam * N) <= pitch          # 真値: J1 の第 1 零点 3.8317/π / ground truth: first zero of J1
assert profile[k] < 1e-4
```

## 断面が 2J1(v)/v の 2 乗に合う / The profile matches [2 J1(v)/v]²

やりたいこと: 断面を、Bessel の積分で numpy だけで別に計算した [2J1(v)/v]² と突き合わせる(op とは別の J1 の計算)。
Task: Compare the radial cut with [2 J1(v)/v]² where J1 comes from Bessel's integral in plain numpy (a J1 independent of the op's).

```python
import numpy as np
import optics

def bessel_j(n, x):                                  # J_n(x) = (1/π)∫_0^π cos(nτ − x sin τ) dτ(Bessel の積分、numpy だけ)/ Bessel's integral, numpy only
    tau = np.linspace(0.0, np.pi, 2001)
    return np.trapezoid(np.cos(n * tau - np.multiply.outer(np.asarray(x, float), np.sin(tau))), tau, axis=-1) / np.pi

lam, N, pitch = 0.55, 5.6, 0.25
a = optics.airy_pattern(size=65, wavelength_um=lam, f_number=N, pixel_pitch_um=pitch)
r = np.arange(1, 33) * pitch                         # 中心(0)を除く / skip the centre
v = np.pi * r / (lam * N)
expected = (2.0 * bessel_j(1, v) / v) ** 2                    # 別の計算の真値 / independent ground truth
print(a[32, 33:36], expected[:3])
assert a.shape == (65, 65)
assert np.abs(a[32, 33:] - expected).max() < 1e-10
assert np.abs(a - a.T).max() < 1e-15                 # 回転対称 / rotationally symmetric
```

## 関連 / Related

- [pupil_psf](pupil_psf.md)
- [mtf_diffraction](mtf_diffraction.md)
- [encircled_energy](encircled_energy.md)
