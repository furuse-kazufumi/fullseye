# oct_ascan — 干渉スペクトルから A スキャン(深さ方向の反射) / Spectral interferogram to an A-scan (reflection along depth)

op: `octscan.oct_ascan` · 例 2 本 / 2 examples

k 等間隔の干渉スペクトル(`oct_interferogram` の表、λ 等間隔なら先に `oct_k_linearize`)から、DC を除き、窓を掛け、FFT して、深さ `z_um`(片道の光路、空気中 µm)ごとの振幅 `amplitude` と `db` を返す。実数のスペクトルは ±z を区別できないので正の側だけ(鏡像)。
From a k-linear interferogram (`oct_interferogram`'s table; run `oct_k_linearize` first for a lambda-linear one): remove DC, window, FFT, and return `amplitude` and `db` against `z_um` (one-way optical path in air, um). A real spectrum cannot tell ±z apart, so only the positive side is returned (mirror image).

## 鏡の位置と点像の幅 / Mirror position and point-spread width

やりたいこと: 光路 400 µm の所の弱い反射面を合成し(雑音なし、窓なし)、A スキャンのピークが 400 µm、半値全幅が `oct_design` の軸分解能(2 ln 2/π)λ0²/Δλ に 1 % で合うことを確かめる。
Task: Synthesise a weak reflector at 400 um optical path (noiseless, no window); the A-scan peak sits at 400 um and its FWHM matches the `oct_design` axial resolution (2 ln 2/pi) lambda0^2/Δlambda within 1 %.

```python
import math
import numpy as np
import octscan

z_true = 400.0
sample = {"layers": [{"material": 1.0, "thickness_um": 10.0}], "substrate": {"n": 1.05, "n_group": 1.05},
          "surface_um": z_true - 10.0}                          # 空気 10 um の下に n = 1.05 の面
it = octscan.oct_interferogram(sample, center_nm=840.0, bandwidth_nm=50.0, n_pixels=1024, grid="k", noise=False,
                               photons_ref_per_pixel=2e4, photons_mirror_per_pixel=1e6)
a = octscan.oct_ascan(it, window="none", zero_pad=16)
z, y = a["z_um"], np.where(a["z_um"] > 20.0, a["amplitude"], 0.0)   # 0 付近の DC の残りを外す / skip residual DC
i = int(np.argmax(y))
half = y[i] / 2
lo = i
while y[lo] > half:
    lo -= 1
hi = i
while y[hi] > half:
    hi += 1
# 半値の交点を線形補間 / linear interpolation of the half-maximum crossings
z_lo = np.interp(half, [y[lo], y[lo + 1]], [z[lo], z[lo + 1]])
z_hi = np.interp(half, [y[hi], y[hi - 1]], [z[hi], z[hi - 1]])
fwhm = z_hi - z_lo
closed = 2.0 * math.log(2.0) / math.pi * 0.840 ** 2 / 0.050
print(round(float(z[i]), 2), round(float(fwhm), 3), round(closed, 3))    # 400.01, 6.23, 6.227
assert abs(z[i] - z_true) < 0.5
assert abs(fwhm - closed) / closed < 0.01
```

## 深さ範囲を超えた面は 2 z_max − z に折り返す / A surface beyond the depth range folds back to 2 z_max - z

やりたいこと: 標本帯域 760–920 nm から計算した深さ範囲 z_max より 100 µm 深い面は、標本化の折り返しで z_max − 100 µm に見える。測る前に `oct_design` で深さ範囲を確かめる理由。
Task: A surface 100 um beyond the depth range z_max computed from the 760–920 nm sampling band aliases to z_max - 100 um; this is why the depth range is checked with `oct_design` before measuring.

```python
import numpy as np
import octscan

SD = {"center_nm": 840.0, "bandwidth_nm": 50.0, "n_pixels": 1024}
k_min, k_max = 2 * np.pi / 0.920, 2 * np.pi / 0.760
dk = (k_max - k_min) / (1024 - 1)
z_max = np.pi / (2 * dk)
design = octscan.oct_design(grid="k", **SD)
assert abs(design["depth_range_air_um"] - z_max) < 1e-9
z_true = z_max + 100.0
sample = {"layers": [{"material": 1.0, "thickness_um": 10.0}], "substrate": {"n": 1.05, "n_group": 1.05},
          "surface_um": z_true - 10.0}
it = octscan.oct_interferogram(sample, grid="k", noise=False, photons_ref_per_pixel=2e4,
                               photons_mirror_per_pixel=1e6, **SD)
assert np.shape(it["k_rad_per_um"]) == (1024,)
assert np.allclose(it["k_rad_per_um"], np.linspace(k_min, k_max, 1024), rtol=0, atol=1e-12)
a = octscan.oct_ascan(it, window="hann", zero_pad=4)
assert a["z_um"].shape == a["amplitude"].shape == (2048,)
assert abs(a["z_max_um"] - z_max) < 1e-8
z, y = a["z_um"], np.where(a["z_um"] > 20.0, a["amplitude"], 0.0)
z_seen = float(z[np.argmax(y)])
print(round(z_max, 1), round(z_seen, 1))                 # 1117.6 and 1017.8
assert abs(z_seen - (2 * z_max - z_true)) < z_max / 2048               # 真値: 折り返し 2 z_max - z / ground truth: aliasing
```

## 関連 / Related

- [oct_design](oct_design.md)
- [oct_layer_thickness](oct_layer_thickness.md)
