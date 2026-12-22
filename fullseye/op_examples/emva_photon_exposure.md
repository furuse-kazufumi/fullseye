# emva_photon_exposure — 照度から画素あたりの光子数 / Mean photons per pixel from the sensor irradiance

op: `sensorchar.emva_photon_exposure` · 例 2 本 / 2 examples

EMVA 1288 の式 3・4: `μ_p = A E t_exp / (hc/λ)`。単位は規格の便利な単位: `irradiance` [µW/cm²](スカラか 1-D)、`area_um2` [µm²]、`t_exp_ms` [ms]、`wavelength_um` [µm]。負の照度、正でない面積・時間・波長は断る。
EMVA 1288 eq. 3/4: `μ_p = A E t_exp / (hc/λ)`, in the standard's handy units: `irradiance` [µW/cm²] (scalar or 1-D), `area_um2` [µm²], `t_exp_ms` [ms], `wavelength_um` [µm]. Negative irradiance and non-positive area, time or wavelength are refused.

## 物理定数から計算した光子数と比べる / Compare with a count from the physical constants

やりたいこと: 画素 3.45 µm 角、露光 10 ms、波長 525 nm、照度 0.1〜10 µW/cm² の光子数を、SI 単位で手計算した値(エネルギー ÷ 光子 1 個のエネルギー hc/λ)と比べる。
Task: For a 3.45 µm pixel, 10 ms exposure, 525 nm light and 0.1–10 µW/cm², compare with a count worked out in SI units (energy ÷ photon energy hc/λ).

```python
import numpy as np
import sensorchar as SC

E = np.array([0.1, 1.0, 10.0])                        # µW/cm²
mu = SC.emva_photon_exposure(E, area_um2=3.45 ** 2, t_exp_ms=10.0, wavelength_um=0.525)
h, c = 6.62607015e-34, 299792458.0                    # SI 2019 の定義値 / exact SI 2019 values
energy_J = (E * 1e-6 / 1e-4) * (3.45e-6) ** 2 * 10e-3  # W/m² × m² × s
ref = energy_J / (h * c / 525e-9)
print(np.round(mu, 1), np.round(ref, 1))              # 約 315, 3146, 31457 光子 / photons
# 真値: SI 単位での光子数。op は規格 2.1 節の h = 6.6260755e-34 を使うので 3e-6 だけ違う
# Ground truth: photon count in SI units; the op uses the standard's h = 6.6260755e-34, a 3e-6 difference
assert np.abs(mu / ref - 1.0).max() < 1e-5
# 規格の式 4: μ_p = 50.34 · A[µm²] · t[ms] · λ[µm] · E[µW/cm²] / the standard's eq. 4
assert np.abs(mu / (50.34 * 3.45 ** 2 * 10.0 * 0.525 * E) - 1.0).max() < 1e-4
```

## ビニングと露光時間に比例する / Proportional to binning and exposure time

やりたいこと: 2×2 ビニング(面積 4 倍)と露光 3 倍で光子数が 12 倍になること、負の照度を断ることを確かめる。
Task: Check that 2×2 binning (4× area) with 3× the exposure gives 12× the photons, and that a negative irradiance is refused.

```python
import sensorchar as SC

base = float(SC.emva_photon_exposure(2.0, area_um2=5.0 ** 2, t_exp_ms=4.0, wavelength_um=0.6)[0])
binned = float(SC.emva_photon_exposure(2.0, area_um2=4 * 5.0 ** 2, t_exp_ms=12.0, wavelength_um=0.6)[0])
try:
    SC.emva_photon_exposure(-1.0, area_um2=25.0, t_exp_ms=4.0, wavelength_um=0.6)
    refused = False
except ValueError:
    refused = True
print(round(base, 2), round(binned / base, 12), refused)
# 真値: μ_p ∝ A·t / Ground truth: μ_p is linear in area and exposure time
assert abs(binned / base - 12.0) < 1e-12 and refused
```

## 関連 / Related

- [blackbody_spectrum](blackbody_spectrum.md)
