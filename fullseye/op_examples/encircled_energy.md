# encircled_energy — PSF の円内エネルギー / Encircled energy of a point-spread function

op: `optics.encircled_energy` · 例 3 本 / 3 examples

半径 r の円の中にある PSF のエネルギーの割合。`psf` は非負の `image2d`、`pixel_pitch_um` は格子の間隔。円の中心は既定で重心(`'peak'`・`'fft'`・`(行, 列)` も可)。縁の画素は円の中の面積で重み付け。返り値 `(samples, 2)`: 列 0 は半径 (µm)、列 1 は配列の全エネルギーに対する割合。/ Fraction of the array's energy inside radius r; edge pixels weighted by exact area.

## 一様な円板の円内エネルギーは (r/R)² / A uniform disc gives (r/R)²

やりたいこと: 半径 20 画素の一様な円板を PSF として渡し、円内エネルギーが (r/R)² に合う事を確かめる。
Task: Pass a uniform disc of radius 20 pixels as the PSF and check the curve against (r/R)².

```python
import numpy as np
import optics

n, R, pitch = 101, 20.0, 1.0
yy, xx = np.mgrid[:n, :n] - n // 2
disc = (xx ** 2 + yy ** 2 <= R ** 2).astype(float)
ee = optics.encircled_energy(disc, pixel_pitch_um=pitch, samples=41, max_radius_um=40.0, centre=(n // 2, n // 2))
assert ee.shape == (41, 2)
inside = ee[:, 0] <= 18.0                            # 縁の階段を避ける / away from the stair-stepped rim
print(ee[10], (ee[10, 0] / R) ** 2)
assert inside.sum() == 19
assert np.abs(ee[inside, 1] - (ee[inside, 0] / R) ** 2).max() < 0.01   # 真値 (r/R)^2 / ground truth
assert abs(ee[-1, 1] - 1.0) < 1e-12                  # 外側では全部 / everything beyond the disc
```

## ガウス形の PSF は 1 − exp(−r²/2σ²) / A Gaussian PSF gives 1 − exp(−r²/2σ²)

やりたいこと: σ = 3 画素のガウス形の PSF の円内エネルギーを、閉形式 1 − exp(−r²/(2σ²)) と突き合わせる。
Task: Compare the encircled energy of a σ = 3 pixel Gaussian with the closed form 1 − exp(−r²/(2σ²)).

```python
import numpy as np
import optics

n, sigma, pitch = 81, 3.0, 2.0                       # 画素 2 µm → σ = 6 µm / 2 µm pixels
yy, xx = np.mgrid[:n, :n] - n // 2
g = np.exp(-(xx ** 2 + yy ** 2) / (2 * sigma ** 2))
ee = optics.encircled_energy(g, pixel_pitch_um=pitch, samples=31, max_radius_um=30.0)
s_um = sigma * pitch
truth = 1.0 - np.exp(-ee[:, 0] ** 2 / (2 * s_um ** 2))
print(ee[10], truth[10])
assert ee.shape == (31, 2)
assert np.abs(ee[3:, 1] - truth[3:]).max() < 0.01    # 2 画素より内側は粗い(docstring)/ coarse below 2 px
```

## Airy の第 1・第 2 暗輪の内側は 83.8 % と 91.0 % / Inside Airy's first and second dark rings: 83.8 % and 91.0 %

やりたいこと: 円い瞳(pupil_psf)の PSF の円内エネルギーを、Airy の閉形式 1 − J0(v)² − J1(v)²(v = πr/(λN))と第 1・第 2 暗輪で突き合わせる。
Task: Compare the encircled energy of a round-pupil PSF (pupil_psf) with Airy's 1 − J0(v)² − J1(v)² (v = πr/(λN)) at the first and second dark rings.

```python
import numpy as np
import optics

def bessel_j(n, x):                                  # J_n(x) = (1/π)∫_0^π cos(nτ − x sin τ) dτ(Bessel の積分、numpy だけ)/ Bessel's integral, numpy only
    tau = np.linspace(0.0, np.pi, 2001)
    return np.trapezoid(np.cos(n * tau - np.multiply.outer(np.asarray(x, float), np.sin(tau))), tau, axis=-1) / np.pi

n, lam, N, over = 64, 0.55, 5.6, 16
yy, xx = (np.mgrid[:n, :n] - (n - 1) / 2.0) / (n / 2.0)
psf = optics.pupil_psf((xx ** 2 + yy ** 2 <= 1.0).astype(float), wavelength_um=lam, f_number=N, oversample=over)
dx = lam * N * n / psf.shape[0]                      # pupil_psf の細かい格子の間隔 / fine spacing
ee = optics.encircled_energy(psf, pixel_pitch_um=dx, samples=400, centre="fft")
for ring, pct in ((1.2197, 0.838), (2.2331, 0.910)):   # 暗輪の半径 / λN 単位 / dark-ring radii in units of λN
    r = ring * lam * N
    v = np.pi * r / (lam * N)                        # v = π r/(λN)
    truth = 1.0 - bessel_j(0, v) ** 2 - bessel_j(1, v) ** 2
    got = np.interp(r, ee[:, 0], ee[:, 1])
    print(ring, got, truth)
    assert abs(truth - pct) < 0.001                  # 教科書の値 / textbook values
    assert abs(got - truth) < 0.01
```

## 関連 / Related

- [energy_radii](energy_radii.md)
- [pupil_psf](pupil_psf.md)
- [psf_from_opd](psf_from_opd.md)
- [airy_pattern](airy_pattern.md)
