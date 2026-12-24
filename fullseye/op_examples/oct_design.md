# oct_design — OCT の性能を撮る前に閉形式で(軸分解能・深さ範囲・横分解能) / OCT performance in closed form before measuring

op: `octscan.oct_design` · 例 3 本 / 3 examples

軸分解能 δz = (2 ln 2/π) λ0²/Δλ(A スキャンの振幅 FWHM。空気中、波数でガウスの光源、窓なし。媒質の中は ÷ n_g)、深さ範囲 z_max = π/(2 δk)、roll-off、SNR、横方向の 1/e² 強度直径 2 w₀ と焦点深度 2 z_R。`mode="sd"`(分光器)か `"ss"`(波長掃引)。
Axial resolution delta_z = (2 ln 2/pi) lambda0^2/Δlambda (A-scan amplitude FWHM in air for a Gaussian spectrum in wavenumber without a window, divided by n_g in a medium), depth range z_max = pi/(2 delta_k), roll-off, SNR, lateral 1/e² intensity diameter 2 w₀ and depth of focus 2 z_R. `mode="sd"` (spectrometer) or `"ss"` (swept source).

## 840 nm・帯域 50 nm の軸分解能 / Axial resolution at 840 nm with 50 nm bandwidth

やりたいこと: 中心 840 nm・帯域 50 nm の光源の軸分解能を教科書の式で検算し、群屈折率 1.4 の試料の中ではその 1/1.4 になることを確かめる。窓(hann)を掛けると広がる(`window_broadening` 倍)。
Task: Check the axial resolution of an 840 nm, 50 nm-bandwidth source against the textbook formula, and that inside a sample of group index 1.4 it is 1/1.4 of that; the hann window broadens it (by `window_broadening`).

```python
import math
import numpy as np
from scipy.optimize import brentq
import octscan

d = octscan.oct_design(center_nm=840.0, bandwidth_nm=50.0, n_pixels=2048, grid="k", n_group=1.4)
closed_um = 2.0 * math.log(2.0) / math.pi * 0.840 ** 2 / 0.050          # 真値 / ground truth
print(round(d["axial_resolution_air_um"], 3), round(d["axial_resolution_um"], 3))   # 6.227 4.448
assert abs(d["axial_resolution_air_um"] - closed_um) < 1e-9
assert abs(d["axial_resolution_um"] - closed_um / 1.4) < 1e-9
# 片道深さ z に対する往復位相 2kz の有限和 / Finite Fourier sum for round-trip phase 2kz at one-way depth z.
k0 = 2 * np.pi / 0.840
k = np.linspace(2 * np.pi / 0.920, 2 * np.pi / 0.760, 2048)
dk_fwhm = 2 * np.pi * 0.050 / 0.840 ** 2
source = np.exp(-4 * np.log(2) * ((k - k0) / dk_fwhm) ** 2)


def fwhm(weights):
    """ピークを規格化した振幅の半値全幅 / FWHM of the peak-normalised amplitude."""
    def half_crossing(z):
        return abs(np.dot(weights, np.exp(2j * (k - k0) * z))) / weights.sum() - 0.5
    return 2 * brentq(half_crossing, 0, 10)


unwindowed = fwhm(source)
windowed = fwhm(source * np.hanning(k.size))
# 実装の離散格子での半値計数を許す / Allow for the operator's half-height bin counting.
assert abs(d["window_broadening"] - windowed / unwindowed) < 0.003
assert abs(d["axial_resolution_windowed_um"] - windowed / 1.4) < 0.015
```

## 深さ範囲(ナイキスト)と横分解能・焦点深度 / Depth range (Nyquist), lateral resolution and depth of focus

やりたいこと: k 等間隔の分光器で深さ範囲が π/(2 δk) であること、ビームのくびれ半径 6 µm で横分解能 2 w0 = 12 µm、焦点深度 2 z_R = 2π w₀² n/λ であることを確かめる。n は位相屈折率で、ここでは無分散として API の群屈折率 n_g と等しく置く。横方向の振幅 FWHM は w₀√(2 ln 2)。
Task: With a k-linear spectrometer the depth range is pi/(2 delta_k); a 6 µm beam waist gives a 1/e² intensity diameter 2 w₀ = 12 µm, a lateral amplitude FWHM w₀√(2 ln 2) and a depth of focus 2 z_R = 2πw₀²n/λ. The phase index n equals the API's group index n_g in this nondispersive example.

```python
import math
import octscan

d = octscan.oct_design(840.0, 50.0, 2048, grid="k", beam_waist_um=6.0, n_group=1.5)
print(round(d["depth_range_air_um"], 1), d["lateral_resolution_um"], round(d["depth_of_focus_um"], 2))
dk = (2 * math.pi / 0.760 - 2 * math.pi / 0.920) / (2048 - 1)
z_max = math.pi / (2 * dk)
assert abs(d["dk_pixel"] - dk) < 1e-12
assert abs(d["depth_range_air_um"] - z_max) < 1e-9
assert abs(d["depth_range_um"] - z_max / 1.5) < 1e-9
assert abs(d["lateral_fwhm_um"] - math.sqrt(2 * math.log(2)) * 6.0) < 1e-9
assert d["lateral_resolution_um"] == 2 * 6.0
assert abs(d["depth_of_focus_um"] - 2.0 * math.pi * 6.0 ** 2 * 1.5 / 0.840) < 1e-9
```

## 波長掃引の −6 dB の深さは線幅で決まる / Swept source: the -6 dB depth is set by the linewidth

やりたいこと: 1310 nm の波長掃引光源(瞬時線幅 0.5 nm)の −6 dB の深さが閉形式 (ln 2/π) λ0²/δλ に 1 % で合うことを確かめる。
Task: For a 1310 nm swept source with 0.5 nm instantaneous linewidth, the -6 dB depth matches (ln 2/pi) lambda0^2/delta_lambda within 1 %.

```python
import math
import octscan

d = octscan.oct_design(1310.0, 100.0, 2048, mode="ss", linewidth_nm=0.5)
closed_um = math.log(2.0) / math.pi * 1.310 ** 2 / 0.0005
print(round(d["rolloff_6db_air_um"], 1), round(closed_um, 1))
assert abs(d["rolloff_6db_air_um"] - closed_um) / closed_um < 0.01
```

## 関連 / Related

- [oct_ascan](oct_ascan.md)
- [oct_layer_thickness](oct_layer_thickness.md)
- [gaussian_beam](gaussian_beam.md)
- PoC: `examples/poc_industrial_oct.py`
