# spectrometer_bandpass — 分光器の帯域の幅(スリット・画素・回折) / Spectrometer bandpass from slit, pixel and diffraction

op: `gratingspec.spectrometer_bandpass` · 例 2 本 / 2 examples

`design` は `czerny_turner_design` の表。波長ごとに、スリットの像の幅、逆線分散、スリット・画素・回折それぞれで決まる幅、装置関数(回折 ⊗ スリット ⊗ 画素)の FWHM、分解能、どれが支配的か(`regime`)を返す。
`design` is a `czerny_turner_design` table. Per wavelength: slit image width, reciprocal dispersion, the slit-, pixel- and diffraction-limited widths, the FWHM of the instrument function (diffraction ⊗ slit ⊗ pixel), resolving power and the dominant term (`regime`).

## スリットで決まる帯域を Palmer の式で / The slit-limited bandpass against Palmer's formula

やりたいこと: スリット 25 µm、コリメータ 52.083 mm の設計で、スリットで決まる帯域 w d cos α/(m f_col)(波長に依らない)を手で計算した値と比べ、円形瞳の OTF にスリットと画素の sinc を掛け、逆余弦積分で装置関数の半値幅も求める。
Task: With a 25 um slit and a 52.083 mm collimator, the slit-limited bandpass w d cos alpha/(m f_col) (independent of wavelength) matches a hand calculation, Compute the instrument FWHM independently by multiplying the circular-pupil OTF by the slit and pixel sinc factors and integrating the inverse cosine transform.

```python
import math
import numpy as np
from scipy.integrate import quad
from scipy.optimize import brentq
import gratingspec

D = gratingspec.czerny_turner_design()
B = gratingspec.spectrometer_bandpass(D, slit_width_um=25.0, pixel_um=14.0, input_na=0.1)
wavelengths = np.linspace(500.0, 750.0, 5)
for key in ("wavelengths_nm", "slit_limited_nm", "fwhm_nm", "resolving_power"):
    assert B[key].shape == (5,), key
assert np.array_equal(B["wavelengths_nm"], wavelengths)
assert B["regime"] == ["slit"] * 5

alpha, d_nm, f_col = math.radians(9.0), 1e6 / 1200.0, 52.083
beta = np.arcsin(wavelengths / d_nm - np.sin(alpha))
tan_edges = np.tan(beta[[0, -1]] - beta[2])
f_camera = 28.672 / (tan_edges[1] - tan_edges[0])
slit_nm = 25e-3 * d_nm * math.cos(alpha) / f_col
pixel_nm = 14e-3 * d_nm * np.cos(beta) * np.cos(beta - beta[2]) ** 2 / f_camera
grooves = 2 * f_col * math.tan(math.asin(0.1)) * 1200 / math.cos(alpha)
assert np.allclose(B["slit_limited_nm"], slit_nm, rtol=0, atol=1e-12)


def convolved_fwhm(rayleigh_nm, pixel_width_nm):
    """円形瞳と二つの矩形の半値幅 / FWHM of a circular pupil convolved with two boxes."""
    def lsf(offset_nm):
        def integrand(s):
            otf = 2 / np.pi * (np.arccos(s) - s * np.sqrt(1 - s * s))
            return (otf * np.sinc(s * slit_nm / rayleigh_nm) * np.sinc(s * pixel_width_nm / rayleigh_nm)
                    * np.cos(2 * np.pi * s * offset_nm / rayleigh_nm))
        return quad(integrand, 0, 1)[0]

    half = lsf(0.0) / 2.0
    return 2 * brentq(lambda x: lsf(x) - half, 0, slit_nm + pixel_width_nm + rayleigh_nm)


widths = np.array([convolved_fwhm(w / grooves, p) for w, p in zip(wavelengths, pixel_nm, strict=True)])
# FFT 格子と半値補間の誤差を許す / Allow FFT discretisation and half-height interpolation error.
assert np.allclose(B["fwhm_nm"], widths, rtol=0, atol=2e-4)
assert np.allclose(B["resolving_power"], wavelengths / widths, rtol=0, atol=1.0)
print(np.round(B["fwhm_nm"], 4), round(slit_nm, 5), B["regime"])
```

## 照らされた溝の数と回折の限界 / Illuminated grooves and the diffraction limit

やりたいこと: 入射の NA = 0.1 で平行になったビームの直径 D = 2 f_col tan(asin NA)、照らされた溝の数 N = D/(d cos α)、Rayleigh の限界 λ/(mN) を手で計算して比べる。スリットと画素を 0 にすると回折だけが残る。Rayleigh 指標、円形瞳での線像の FWHM、分解能 λ/FWHM をそれぞれ検査する。
Task: The collimated beam diameter D = 2 f_col tan(asin NA) for NA = 0.1, illuminated grooves N = D/(d cos alpha) and the Rayleigh limit lambda/(mN) match a hand calculation; Only diffraction remains with the slit and pixel widths set to zero. Check the Rayleigh indicator, the circular-pupil line FWHM, and the resolving power λ/FWHM separately.

```python
import math
import numpy as np
from scipy.integrate import quad
from scipy.optimize import brentq
import gratingspec

D = gratingspec.czerny_turner_design()
B = gratingspec.spectrometer_bandpass(D, slit_width_um=0.0, pixel_um=0.0, input_na=0.1)
wavelengths = np.linspace(500.0, 750.0, 5)
for key in ("wavelengths_nm", "rayleigh_limit_nm", "fwhm_nm", "diffraction_fwhm_nm", "resolving_power"):
    assert B[key].shape == (5,), key
assert np.array_equal(B["wavelengths_nm"], wavelengths)
assert B["regime"] == ["diffraction"] * 5
beam_mm = 2 * 52.083 * math.tan(math.asin(0.1))
N = beam_mm * 1200.0 / math.cos(math.radians(9.0))
rayleigh = wavelengths / N


def circular_lsf(x):
    """円形瞳の OTF の逆余弦積分 / Inverse cosine transform of the circular-pupil OTF."""
    return quad(lambda s: (2 / np.pi) * (np.arccos(s) - s * np.sqrt(1 - s * s))
                * np.cos(2 * np.pi * s * x), 0, 1)[0]


half = circular_lsf(0.0) / 2
widths = 2 * brentq(lambda x: circular_lsf(x) - half, 0, 1) * rayleigh
assert abs(B["beam_diameter_mm"] - beam_mm) < 1e-9
assert abs(B["grooves_illuminated"] - N) < 1e-6
assert np.allclose(B["rayleigh_limit_nm"], rayleigh, rtol=0, atol=1e-12)
assert np.allclose(B["fwhm_nm"], widths, rtol=0, atol=1e-5)
assert np.allclose(B["diffraction_fwhm_nm"], widths, rtol=0, atol=1e-5)
assert np.allclose(B["resolving_power"], wavelengths / widths, rtol=0, atol=2.0)
print(round(B["beam_diameter_mm"], 4), round(N, 1), B["regime"][2])
```

## 関連 / Related

- [czerny_turner_design](czerny_turner_design.md)
- [grating_dispersion](grating_dispersion.md)
