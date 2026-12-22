# spectrometer_bandpass — 分光器の帯域の幅(スリット・画素・回折) / Spectrometer bandpass from slit, pixel and diffraction

op: `gratingspec.spectrometer_bandpass` · 例 2 本 / 2 examples

`design` は `czerny_turner_design` の表。波長ごとに、スリットの像の幅、逆線分散、スリット・画素・回折それぞれで決まる幅、装置関数(回折 ⊗ スリット ⊗ 画素)の FWHM、分解能、どれが支配的か(`regime`)を返す。
`design` is a `czerny_turner_design` table. Per wavelength: slit image width, reciprocal dispersion, the slit-, pixel- and diffraction-limited widths, the FWHM of the instrument function (diffraction ⊗ slit ⊗ pixel), resolving power and the dominant term (`regime`).

## スリットで決まる帯域を Palmer の式で / The slit-limited bandpass against Palmer's formula

やりたいこと: スリット 25 µm、コリメータ 52.083 mm の設計で、スリットで決まる帯域 w d cos α/(m f_col)(波長に依らない)を手で計算した値と比べ、FWHM がそれに近いこと(`regime` = "slit")を確かめる。
Task: With a 25 um slit and a 52.083 mm collimator, the slit-limited bandpass w d cos alpha/(m f_col) (independent of wavelength) matches a hand calculation, and the FWHM is close to it (`regime` = "slit").

```python
import math
import numpy as np
import gratingspec

D = gratingspec.czerny_turner_design()
B = gratingspec.spectrometer_bandpass(D, slit_width_um=25.0, pixel_um=14.0, input_na=0.1)
slit_nm = 25e-3 * D["groove_spacing_nm"] * math.cos(math.radians(D["incidence_deg"])) / (1 * D["collimator_f_mm"])
print(np.round(B["fwhm_nm"], 4), round(slit_nm, 5), B["regime"])   # about 0.397 nm each, 0.39508, all "slit"
assert np.allclose(B["slit_limited_nm"], slit_nm, rtol=1e-12)
assert all(r == "slit" for r in B["regime"]) and len(B["regime"]) == 5
assert np.all(np.abs(B["fwhm_nm"] - slit_nm) / slit_nm < 0.02)
```

## 照らされた溝の数と回折の限界 / Illuminated grooves and the diffraction limit

やりたいこと: 入射の NA = 0.1 で平行になったビームの直径 D = 2 f_col tan(asin NA)、照らされた溝の数 N = D/(d cos α)、Rayleigh の限界 λ/(mN) を手で計算して比べる。スリットと画素を 0 にすると回折だけが残り、分解能が上がる。
Task: The collimated beam diameter D = 2 f_col tan(asin NA) for NA = 0.1, illuminated grooves N = D/(d cos alpha) and the Rayleigh limit lambda/(mN) match a hand calculation; with slit and pixel set to 0 only diffraction remains and the resolving power rises.

```python
import math
import numpy as np
import gratingspec

D = gratingspec.czerny_turner_design()
B = gratingspec.spectrometer_bandpass(D, slit_width_um=0.0, pixel_um=0.0, input_na=0.1)
beam_mm = 2 * D["collimator_f_mm"] * math.tan(math.asin(0.1))
N = beam_mm * 1e6 / (D["groove_spacing_nm"] * math.cos(math.radians(D["incidence_deg"])))
print(round(B["beam_diameter_mm"], 4), round(N, 1), B["regime"][2])    # 10.4691 12719.5 diffraction
assert abs(B["beam_diameter_mm"] - beam_mm) < 1e-9
assert abs(B["grooves_illuminated"] - N) < 1e-6
assert np.allclose(B["rayleigh_limit_nm"], B["wavelengths_nm"] / N, rtol=1e-12)
assert all(r == "diffraction" for r in B["regime"])
```

## 関連 / Related

- [czerny_turner_design](czerny_turner_design.md)
- [grating_dispersion](grating_dispersion.md)
