# chromatic_confocal_probe — クロマティック共焦点の較正表(波長 → 焦点の位置) / Chromatic confocal calibration table (wavelength → focus position)

op: `chromconf.chromatic_confocal_probe` · 例 2 本 / 2 examples

対物レンズの処方(`raytrace.lens_system` と同じ形)に平行光を入れ、波長ごとの近軸の焦点、像側の NA、縦の球面収差、鏡で較正したピークの位置を返す。既定は重フリントの非球面の単レンズ(f ≈ 16 mm)。返り値は JSON にできる dict。較正表が波長に対して単調でない処方は ValueError。
Feeds collimated light into an objective prescription (same form as `raytrace.lens_system`) and returns, per wavelength, the paraxial focus, image-side NA, longitudinal spherical aberration and the mirror-calibrated peak position. The default is a dense-flint aspheric singlet (f ≈ 16 mm). The result is a JSON-able dict; a non-monotonic calibration raises ValueError.

## 近軸の焦点を raytrace の近軸追跡で検算 / Paraxial focus checked with raytrace's paraxial trace

やりたいこと: 較正表の近軸の焦点(`origin_mm` からの µm)が、同じ処方を `raytrace.paraxial_trace` で波長ごとに追跡した後側焦点距離と一致することを確かめる。短い波長ほど近くに焦点を結ぶ(正常分散)。
Task: The table's paraxial focus (µm from `origin_mm`) equals the back focal length from `raytrace.paraxial_trace` of the same prescription at each wavelength; shorter wavelengths focus closer (normal dispersion).

```python
import numpy as np
import chromconf
import raytrace as RT

probe = chromconf.chromatic_confocal_probe(wl_min_nm=450.0, wl_max_nm=700.0, n_points=26)
bfl = []
for w in probe["wavelength_nm"]:
    system = RT.lens_system(probe["surfaces"], stop=probe["stop"], wavelength_um=w / 1000.0)
    bfl.append(RT.paraxial_trace(system)["bfl"])
paraxial_from_rt_um = (np.array(bfl) - probe["origin_mm"]) * 1e3
print(round(probe["range_um"], 1), round(float(paraxial_from_rt_um[-1]), 1))   # 1190.6 and about 1181
assert np.max(np.abs(paraxial_from_rt_um - np.array(probe["paraxial_um"]))) < 1e-6
assert np.all(np.diff(probe["paraxial_um"]) > 0)
```

## 較正の幅と λ/NA² の閉形式 / Calibrated response width against the lambda/NA^2 closed form

やりたいこと: 収差の無い鏡面の応答の半値全幅 `fwhm_closed_um` が、sinc² の半値から解いた 2·(2 x_half) λ/(8π sin²(α/2)) と一致すること、較正表が 0 から単調に増え、最後の値が `range_um` であることを確かめる。
Task: The aberration-free mirror FWHM `fwhm_closed_um` equals 2·(2 x_half) lambda/(8 pi sin^2(alpha/2)) from the half maximum of sinc^2, and the calibration starts at 0, increases monotonically and ends at `range_um`.

```python
import math
import numpy as np
from scipy.optimize import brentq
import chromconf

probe = chromconf.chromatic_confocal_probe()
x_half = brentq(lambda x: (math.sin(x) / x) ** 2 - 0.5, 0.5, 2.5)
closed = []
for w, na in zip(probe["wavelength_nm"], probe["na"]):
    s2 = (1.0 - math.sqrt(1.0 - na * na)) / 2.0
    closed.append(4.0 * x_half * (w / 1000.0) / (8.0 * math.pi * s2))
cal = np.array(probe["calibration_um"])
print(round(probe["fwhm_closed_um"][0], 3), round(closed[0], 3))          # 15.064 both
assert np.allclose(probe["fwhm_closed_um"], closed, rtol=1e-6)
assert cal[0] == 0.0 and np.all(np.diff(cal) > 0) and abs(cal[-1] - probe["range_um"]) < 1e-9
```

## 関連 / Related

- [chromatic_confocal_readout](chromatic_confocal_readout.md)
- [confocal_axial_response](confocal_axial_response.md)
- [lens_system](lens_system.md)
- PoC: `examples/poc_chromatic_confocal.py`
