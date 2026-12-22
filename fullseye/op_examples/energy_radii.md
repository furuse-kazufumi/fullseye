# energy_radii — エネルギーの決まった割合を含む半径(50 / 80 / 90 %) / Radius holding a given fraction of a PSF's energy

op: `optics.energy_radii` · 例 2 本 / 2 examples

円内(`kind='circle'`)または正方形内(`kind='square'`)のエネルギーの曲線を、`fractions` の各割合について二分法で解く。返り値: `{"kind", "fractions", "radius_um", "diameter_um", "centre_px"}`(正方形では半幅)。配列の中で届かない割合は ValueError。/ Solves the encircled or ensquared energy curve by bisection; a fraction the array never reaches raises.

## ガウス形の PSF の半径は σ√(−2 ln(1 − p)) / Gaussian radii are σ√(−2 ln(1 − p))

やりたいこと: σ = 3 画素(画素 2 µm)のガウス形の PSF で、50・80・90 % の半径を閉形式 σ√(−2 ln(1 − p)) と突き合わせる。
Task: For a σ = 3 pixel Gaussian PSF (2 µm pixels) compare the 50, 80 and 90 % radii with σ√(−2 ln(1 − p)).

```python
import numpy as np
import optics

n, sigma, pitch = 81, 3.0, 2.0
yy, xx = np.mgrid[:n, :n] - n // 2
g = np.exp(-(xx ** 2 + yy ** 2) / (2 * sigma ** 2))
r = optics.energy_radii(g, pixel_pitch_um=pitch, fractions=(0.5, 0.8, 0.9))
truth = [sigma * pitch * np.sqrt(-2.0 * np.log(1.0 - p)) for p in (0.5, 0.8, 0.9)]   # 閉形式 / closed form
print(r["radius_um"], truth)                         # 約 7.05, 10.80, 12.91 µm(真値 7.06, 10.76, 12.88)
assert len(r["radius_um"]) == 3
assert np.abs(np.array(r["radius_um"]) - np.array(truth)).max() < 0.1
assert np.abs(np.array(r["centre_px"]) - 40.0).max() < 1e-9   # 重心 = 配列の中心 / centroid at the array centre
```

## Airy の 50・80 % の半径を独立の根の探索と突き合わせる / Airy 50 and 80 % radii against an independent root find

やりたいこと: 円い瞳(pupil_psf、λ = 0.55 µm、F5.6)の PSF の 50・80 % の半径を、1 − J0(v)² − J1(v)² = p(v = πr/(λN))を numpy だけの二分法で別に解いた値と突き合わせる(J0・J1 は Bessel の積分)。
Task: Compare the 50 and 80 % radii of a round-pupil PSF (pupil_psf, λ = 0.55 µm, f/5.6) with 1 − J0(v)² − J1(v)² = p (v = πr/(λN)) solved separately by bisection in plain numpy (J0 and J1 from Bessel's integral).

```python
import numpy as np
import optics

def bessel_j(n, x):                                  # J_n(x) = (1/π)∫_0^π cos(nτ − x sin τ) dτ(Bessel の積分、numpy だけ)/ Bessel's integral, numpy only
    tau = np.linspace(0.0, np.pi, 2001)
    return np.trapezoid(np.cos(n * tau - np.multiply.outer(np.asarray(x, float), np.sin(tau))), tau, axis=-1) / np.pi

n, lam, N = 64, 0.55, 5.6
yy, xx = (np.mgrid[:n, :n] - (n - 1) / 2.0) / (n / 2.0)
psf = optics.pupil_psf((xx ** 2 + yy ** 2 <= 1.0).astype(float), wavelength_um=lam, f_number=N, oversample=16)
dx = lam * N * n / psf.shape[0]
got = optics.energy_radii(psf, pixel_pitch_um=dx, fractions=(0.5, 0.8), centre="fft")["radius_um"]

def ee(r):                                           # Airy の円内エネルギー / Airy encircled energy
    v = np.pi * r / (lam * N)
    return 1.0 - bessel_j(0, v) ** 2 - bessel_j(1, v) ** 2

def solve(p, lo=0.01, hi=1.2197 * lam * N):        # 二分法(第 1 暗輪までは単調増加)/ bisection; monotonic up to the first ring
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if ee(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)

truth = [solve(p) for p in (0.5, 0.8)]
print(got, truth)                                    # 約 1.64 と 2.76 µm / about 1.64 and 2.76 µm
assert len(got) == 2
assert np.abs(np.array(got) - np.array(truth)).max() < 0.03
```

## 関連 / Related

- [encircled_energy](encircled_energy.md)
- [pupil_psf](pupil_psf.md)
