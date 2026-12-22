# chromatic_confocal_probe — クロマティック共焦点の較正表(波長 → 焦点の位置) / Chromatic confocal calibration table (wavelength → focus position)

op: `chromconf.chromatic_confocal_probe` · 例 2 本 / 2 examples

対物レンズの処方(`raytrace.lens_system` と同じ形)に平行光を入れ、波長ごとの近軸の焦点、像側の NA、縦の球面収差、鏡で較正したピークの位置を返す。既定は重フリントの非球面の単レンズ(f ≈ 16 mm)。返り値は JSON にできる dict。較正表が波長に対して単調でない処方は ValueError。
Feeds collimated light into an objective prescription (same form as `raytrace.lens_system`) and returns, per wavelength, the paraxial focus, image-side NA, longitudinal spherical aberration and the mirror-calibrated peak position. The default is a dense-flint aspheric singlet (f ≈ 16 mm). The result is a JSON-able dict; a non-monotonic calibration raises ValueError.

## 処方と Sellmeier 式から近軸の焦点を検算 / Paraxial focus from the prescription and Sellmeier equation

既定の対物は平面で入射し、半径 R の曲面から空気へ出射する。Sellmeier 式で求めた屈折率 n(λ) から、後側焦点距離 |R|/(n−1) を検算する。短い波長ほど近くに焦点を結ぶ。
Collimated light enters through the plano surface of the default objective and exits through a curved surface of radius R into air. Check the back focal length |R|/(n−1) using the Sellmeier index at each wavelength. Shorter wavelengths focus closer.

```python
import numpy as np
import chromconf

probe = chromconf.chromatic_confocal_probe(wl_min_nm=450.0, wl_max_nm=700.0, n_points=26)
wl_nm = np.linspace(450.0, 700.0, 26)
assert np.shape(probe["wavelength_nm"]) == np.shape(probe["paraxial_um"]) == (26,)
assert np.array_equal(probe["wavelength_nm"], wl_nm)


# 同梱の N-SF66 Sellmeier 係数(λ は µm) / Bundled N-SF66 Sellmeier coefficients (λ in µm).
def index(wavelength_um):
    b = (2.0245976, 0.470187196, 2.59970433)
    c = (0.0147053225, 0.0692998276, 161.817601)
    l2 = wavelength_um ** 2
    return np.sqrt(1 + sum(bi * l2 / (l2 - ci) for bi, ci in zip(b, c)))


radius_mm = 16.0 * (index(0.575) - 1.0)
expected = radius_mm / (index(wl_nm / 1000) - 1.0)
bfl = np.asarray(probe["paraxial_um"]) / 1000 + probe["origin_mm"]
assert np.allclose(bfl, expected, rtol=0, atol=1e-9)
assert abs(probe["working_distance_mm"] - expected[0]) < 1e-9
print(round(bfl[0], 6), round(bfl[-1], 6))
```

## 較正の幅と λ/NA² の閉形式 / Calibrated response width against the lambda/NA^2 closed form

無収差の鏡面 FWHM を、対物の NA と sinc² の半値から計算する。較正距離は収差込みの応答ピークの移動量。縁光線を Snell の式で求め、瞳積分を別に計算してピーク位置を検算する。
Compute the aberration-free mirror FWHM from the objective NA and the half maximum of sinc². The calibration span measures the movement of the aberrated response peak. Use Snell's law for the marginal ray and an independent pupil integral to check the peak positions.

```python
import math
import numpy as np
from scipy.optimize import brentq, minimize_scalar
import chromconf

probe = chromconf.chromatic_confocal_probe()
wl_nm = np.linspace(450.0, 700.0, 26)
for key in ("wavelength_nm", "calibration_um", "na", "fwhm_closed_um"):
    assert np.shape(probe[key]) == (26,), key
assert np.array_equal(probe["wavelength_nm"], wl_nm)


# 同梱の N-SF66 Sellmeier 係数(λ は µm) / Bundled N-SF66 Sellmeier coefficients (λ in µm).
def index(wavelength_um):
    b = (2.0245976, 0.470187196, 2.59970433)
    c = (0.0147053225, 0.0692998276, 161.817601)
    l2 = wavelength_um ** 2
    return np.sqrt(1 + sum(bi * l2 / (l2 - ci) for bi, ci in zip(b, c)))


wl_um = wl_nm / 1000
n_center = index(0.575)
radius = -16.0 * (n_center - 1.0)
n = index(wl_um)
bfl = -radius / (n - 1.0)
aperture = 2.5
na = np.sin(np.arctan(aperture / bfl))
cos_alpha = np.sqrt(1.0 - na ** 2)
assert np.allclose(probe["na"], na, rtol=0, atol=1e-12)
x_half = brentq(lambda x: (math.sin(x) / x) ** 2 - 0.5, 0.5, 2.5)
closed = x_half * wl_um / (np.pi * (1.0 - cos_alpha))
assert np.allclose(probe["fwhm_closed_um"], closed, rtol=0, atol=1e-8)

# 非球面のサグと法線、Snell の式で縁光線の焦点を求める / Conic sag, normal and marginal focus by Snell's law.
conic = -n_center ** 2
sag = aperture ** 2 / (radius * (1 + np.sqrt(1 - (1 + conic) * (aperture / radius) ** 2)))
normal_angle = np.arctan(-aperture / (radius - (1 + conic) * sag))
exit_angle = normal_angle - np.arcsin(n * np.sin(normal_angle))
marginal_focus = sag - aperture / np.tan(exit_angle)
lsa_um = (marginal_focus - bfl) * 1000
nodes, weights = np.polynomial.legendre.leggauss(64)


def peak_offset(wavelength, cos_edge, lsa, width):
    """瞳積分で鏡面応答の主極大を求める / Find the main mirror peak by pupil quadrature."""
    c = cos_edge + (1 - cos_edge) * (nodes + 1) / 2
    wavefront = -lsa * (1 - c * c) ** 2 / (4 * (1 - cos_edge * cos_edge))

    def negative_intensity(z):
        phase = 4 * np.pi * (z * (1 - c) + wavefront) / wavelength
        return -abs(np.dot(weights / 2, np.exp(1j * phase))) ** 2

    midpoint = lsa / 2
    fit = minimize_scalar(negative_intensity, method="bounded",
                          bounds=(midpoint - width / 2, midpoint + width / 2))
    assert fit.success
    return fit.x


offsets = np.array([peak_offset(w, c, s, f) for w, c, s, f in zip(wl_um, cos_alpha, lsa_um, closed, strict=True)])
focal_positions = bfl * 1000 + offsets
expected = focal_positions - focal_positions[0]
cal = np.asarray(probe["calibration_um"])
assert cal[0] == 0 and np.all(np.diff(cal) > 0)
assert np.allclose(cal, expected, rtol=0, atol=0.01)
assert abs(probe["range_um"] - expected[-1]) < 0.01
print(round(float(closed[0]), 3), round(float(closed[-1]), 3), round(float(expected[-1]), 3))
```

## 関連 / Related

- [chromatic_confocal_readout](chromatic_confocal_readout.md)
- [confocal_axial_response](confocal_axial_response.md)
- [lens_system](lens_system.md)
- PoC: `examples/poc_chromatic_confocal.py`
