# psf_from_opd — 実際の(収差のある)瞳の回折 PSF / Diffraction PSF of the real, aberrated pupil

op: `lensimage.psf_from_opd` · 例 2 本 / 2 examples

処方の射出瞳の OPD(`raytrace.opd_samples`)から瞳関数 `mask·exp(i2πW)` を作り、`|FFT|²` を和 1 の `image2d` で返す。細かい格子の間隔は `λ·F#·(size−1)/M ≈ λ·F#/oversample`(`F# = 1/(2·NA)`)。`pixel_pitch_um` を渡すと検出器の画素に面積積分する。/ Pupil function from the traced OPD; unit-sum PSF, optionally binned onto pixels.

## 絞った単レンズは Airy:第 1 暗輪に 83.8 % / A stopped-down singlet gives the Airy pattern: 83.8 % inside the first ring

やりたいこと: 平凸レンズを半径 1 mm に絞り(F50、収差はほぼ無い)、PSF の第 1 暗輪 1.22·λ·F# の内側のエネルギーが Airy の 83.8 %(1 − J0² − J1²)に合う事を確かめる。
Task: Stop a plano-convex lens to 1 mm (f/50, nearly aberration-free) and check that the energy inside 1.22·λ·F# is Airy's 83.8 % (1 − J0² − J1²).

```python
import numpy as np
import lensimage
import optics
import raytrace as RT

def bessel_j(n, x):                                  # J_n(x) = (1/π)∫_0^π cos(nτ − x sin τ) dτ(Bessel の積分、numpy だけ)/ Bessel's integral, numpy only
    tau = np.linspace(0.0, np.pi, 2001)
    return np.trapezoid(np.cos(n * tau - np.multiply.outer(np.asarray(x, float), np.sin(tau))), tau, axis=-1) / np.pi

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 1.0},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
F = RT.paraxial_trace(system)["fno"]
lam = system["wavelength_um"]
pitch = 4.0                                          # 検出器の画素 (µm) / detector pixel
psf = lensimage.psf_from_opd(system, field=0.0, pixel_pitch_um=pitch, oversample=8)
ee = optics.encircled_energy(psf, pixel_pitch_um=pitch, samples=400)
r1 = 1.2197 * lam * F                                # 第 1 暗輪 (µm) / first dark ring
v = np.pi * r1 / (lam * F)          # v = π r/(λF#)(第 1 暗輪で 3.8317)/ first ring at v = 3.8317
truth = 1.0 - bessel_j(0, v) ** 2 - bessel_j(1, v) ** 2                # 0.838(Born & Wolf)
print(F, r1, np.interp(r1, ee[:, 0], ee[:, 1]), truth)
assert abs(psf.sum() - 1.0) < 1e-9
assert abs(np.interp(r1, ee[:, 0], ee[:, 1]) - truth) < 0.01
```

## 収差によるピークの低下(ストレール比)は Maréchal に合う / The aberrated peak drop (Strehl ratio) follows Maréchal

やりたいこと: 縁で約 0.1 波の球面収差を持つ開口(半径 3.83 mm)と、収差の無い開口(半径 1 mm)を同じ「画素 = λF#/8」で比べ、ピークの比(ストレール比)が W040·√(4/45) の RMS からの exp(−(2π·RMS)²) に合う事を確かめる。
Task: Compare the peak of a pupil with about 0.1 wave of spherical aberration (3.83 mm) with an aberration-free one (1 mm), both binned at pixel = λF#/8, and check the Strehl ratio against exp(−(2π·RMS)²) with RMS = W040·√(4/45).

```python
import math
import numpy as np
import lensimage
import raytrace as RT

def peak_over_airy(ap):
    s = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": ap},
                        {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
    lam, F = s["wavelength_um"], RT.paraxial_trace(s)["fno"]
    p = lam * F / 8.0                                # F# に合わせた画素 / pixel scaled to the f-number
    psf = lensimage.psf_from_opd(s, field=0.0, pixel_pitch_um=p, oversample=16)
    w040 = RT.seidel_coefficients(s)["waves"]["S_I"] / 8.0
    return psf.max() / (math.pi / 4.0 * (p / (lam * F)) ** 2), w040   # Airy の中心に対する比 / relative to the Airy peak

ref, _ = peak_over_airy(1.0)                         # 収差なし(W040 = 0.0005 波)/ aberration-free reference
aber, w040 = peak_over_airy(3.83)
strehl = aber / ref
marechal = math.exp(-(2 * math.pi * w040 * math.sqrt(4.0 / 45.0)) ** 2)
print(w040, strehl, marechal)                        # 約 0.1 波、0.966 と 0.966 / about 0.1 wave
assert 0.09 < w040 < 0.11
assert abs(strehl - marechal) < 0.005
```

## 関連 / Related

- [opd_map](opd_map.md)
- [pupil_psf](pupil_psf.md)
- [encircled_energy](encircled_energy.md)
- [wavefront_from_opd](wavefront_from_opd.md)
