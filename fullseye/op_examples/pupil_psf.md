# pupil_psf — 任意の形の瞳の回折 PSF(焦点ずれつき) / Diffraction PSF of an arbitrary pupil, with defocus

op: `optics.pupil_psf` · 例 3 本 / 3 examples

`pupil` は `(n, n)` の振幅透過率(0 = 不透明、1 = 透明)で、格子の全幅が瞳の直径 D(`f_number = f/D`)。波面は `W = defocus_waves·ρ² (+ opd_waves)`、PSF は `|FFT{pupil·exp(i2πW)}|²` を `M = n·oversample` の格子で、和が 1。細かい格子の間隔は `dx = λ·N·n/M`。`pixel_pitch_um` を渡すと画素に面積積分する。/ The grid's full width is the pupil diameter; fine spacing `dx = λ·N·n/M`; sums to 1.

## 円い瞳の第 1 暗輪は 1.22 λN / A round pupil's first dark ring is at 1.22 λN

やりたいこと: 格子いっぱいの円い瞳(64 サンプル)の PSF の第 1 暗輪が、Airy の 1.2197·λ·N に細かい格子の 1 サンプル以内で合う事を確かめる。
Task: For a round pupil filling a 64-sample grid, check the first dark ring against Airy's 1.2197·λ·N to within one fine sample.

```python
import numpy as np
import optics

n, lam, N, over = 64, 0.55, 5.6, 16
yy, xx = (np.mgrid[:n, :n] - (n - 1) / 2.0) / (n / 2.0)
pupil = (xx ** 2 + yy ** 2 <= 1.0).astype(float)    # 円い絞り / round stop
psf = optics.pupil_psf(pupil, wavelength_um=lam, f_number=N, oversample=over)
M = psf.shape[0]
dx = lam * N * n / M                                 # 細かい格子の間隔 (µm) / fine sample spacing
c = M // 2                                           # 中心はサンプル M//2 / centred on sample M//2
profile = psf[c, c:]
k = int(np.argmin(profile[: int(1.6 * lam * N / dx)]))
print(M, dx, k * dx, 1.2197 * lam * N)               # 約 3.85 µm と 3.757 µm
assert abs(psf.sum() - 1.0) < 1e-12
assert abs(k * dx - 1.2197 * lam * N) <= dx          # 真値: J1 の第 1 零点 / ground truth: first zero of J1
```

## 焦点ずれの点像強度は sinc²(W020) / Defocus lowers the peak by sinc²(W020)

やりたいこと: 焦点ずれ W020 = 0.2 波のピークの比(ストレール比)が、焦点ずれだけの波面の厳密な閉形式 [sin(πW)/(πW)]² に合う事を確かめる。
Task: Check the peak ratio (Strehl ratio) at W020 = 0.2 wave of defocus against the exact closed form [sin(πW)/(πW)]² for pure defocus.

```python
import numpy as np
import optics

n = 64
yy, xx = (np.mgrid[:n, :n] - (n - 1) / 2.0) / (n / 2.0)
pupil = (xx ** 2 + yy ** 2 <= 1.0).astype(float)
focus = optics.pupil_psf(pupil, defocus_waves=0.0, oversample=8)
blur = optics.pupil_psf(pupil, defocus_waves=0.2, oversample=8)
strehl = blur.max() / focus.max()
exact = (np.sin(np.pi * 0.2) / (np.pi * 0.2)) ** 2   # |∫0^1 exp(i2πW t) dt|² の真値 / exact for pure defocus
print(strehl, exact)                                 # 0.874 と 0.875
assert abs(strehl - exact) < 0.005
assert abs(blur.sum() - 1.0) < 1e-12                 # エネルギーは保存 / energy conserved
```

## 画素に積分した PSF / The PSF integrated onto detector pixels

やりたいこと: 画素ピッチ λN/8 の画素に積分した PSF が、奇数の正方の配列・中心が画素・和が 1 になり、中心の画素の値が Airy の中心の強度 (π/4)(p/λN)² に合う事を確かめる。
Task: Binned onto pixels of pitch λN/8 the PSF is an odd square array, centred on a pixel, summing to 1, and its centre pixel matches the Airy peak irradiance (π/4)(p/λN)².

```python
import numpy as np
import optics

n, lam, N = 64, 0.55, 5.6
yy, xx = (np.mgrid[:n, :n] - (n - 1) / 2.0) / (n / 2.0)
pupil = (xx ** 2 + yy ** 2 <= 1.0).astype(float)
p = lam * N / 8.0                                    # 画素ピッチ (µm) / pixel pitch
psf = optics.pupil_psf(pupil, wavelength_um=lam, f_number=N, oversample=16, pixel_pitch_um=p)
K = psf.shape[0]
peak_true = np.pi / 4.0 * (p / (lam * N)) ** 2       # 和 1 の Airy の中心の強度 × 画素の面積 / unit-energy Airy peak × pixel area
print(psf.shape, psf[K // 2, K // 2], peak_true)
assert psf.shape[0] == psf.shape[1] and K % 2 == 1
assert abs(psf.sum() - 1.0) < 1e-12
assert psf[K // 2, K // 2] == psf.max()
assert abs(psf[K // 2, K // 2] - peak_true) / peak_true < 0.03   # 画素の中の平均で少し下がる / pixel averaging lowers it slightly
```

## 関連 / Related

- [airy_pattern](airy_pattern.md)
- [defocus_from_shift](defocus_from_shift.md)
- [psf_from_opd](psf_from_opd.md)
- [encircled_energy](encircled_energy.md)
