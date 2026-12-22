# czerny_turner_design — Czerny–Turner 分光器の 1 次設計 / First-order design of a Czerny–Turner spectrometer

op: `gratingspec.czerny_turner_design` · 例 2 本 / 2 examples

平面の格子と 2 枚の凹面鏡。帯域の幅が検出器の長さに一致するカメラの焦点距離、コマを消す軸外し角(Shafer の条件)、波長 → 検出器の位置の写像 x = f tan(β − β_c) を返す。返り値の表は `spectrometer_bandpass` などがそのまま受ける。
Plane grating plus two concave mirrors. Returns the camera focal length that makes the band span one detector length, the coma-free off-axis angle (Shafer's condition) and the wavelength → detector position map x = f tan(beta - beta_c). The table feeds `spectrometer_bandpass` and related ops directly.

## 帯域が検出器にちょうど乗る / The band fits the detector exactly

500–750 nm を 28.672 mm の検出器に並べる。x = 0 は 625 nm の像の位置で、帯域の両端を検出器の縁に合わせるには検出器の中心を両端の中点(約 +1.046 mm)に置く。カメラの焦点距離、線形近似 f = L d cos β_c/(m Δλ)(Feng 2021 の式 16)、鏡の曲率半径 2f を検算する。
For a 500–750 nm band and a 28.672 mm detector, x = 0 is the image of 625 nm. To align both edges, centre the detector at the midpoint of their positions, about +1.046 mm. Check the exact camera focal length, its linear approximation f = L d cos β_c/(m Δλ) (Feng 2021, eq. 16), and the mirror radii 2f.

```python
import math
import gratingspec

D = gratingspec.czerny_turner_design(groove_density_per_mm=1200.0, wavelength_min_nm=500.0, wavelength_max_nm=750.0,
                                     incidence_deg=9.0, collimator_f_mm=52.083, detector_length_mm=28.672)
assert len(D["detector_coverage_mm"]) == len(D["mirror_radii_mm"]) == 2
lo, hi = D["detector_coverage_mm"]
d_nm = 1e6 / 1200.0
sin_alpha = math.sin(math.radians(9.0))
beta_lo, beta_c, beta_hi = (math.asin(w / d_nm - sin_alpha) for w in (500.0, 625.0, 750.0))
tan_lo, tan_hi = math.tan(beta_lo - beta_c), math.tan(beta_hi - beta_c)
f_camera = 28.672 / (tan_hi - tan_lo)
f_linear = 28.672 * d_nm * math.cos(beta_c) / 250.0
assert abs(D["beta_center_deg"] - math.degrees(beta_c)) < 1e-9
assert abs(D["camera_f_mm"] - f_camera) < 1e-9
assert abs(D["camera_f_linear_mm"] - f_linear) < 1e-9
assert abs(lo - f_camera * tan_lo) < 1e-9 and abs(hi - f_camera * tan_hi) < 1e-9
assert abs(D["mirror_radii_mm"][0] - 2 * 52.083) < 1e-12
assert abs(D["mirror_radii_mm"][1] - 2 * f_camera) < 1e-9
print(round(D["camera_f_mm"], 3), round(hi - lo, 6), round((lo + hi) / 2, 6))
```

## 中心の回折角と 2 次で重なる帯域 / Centre diffraction angle and the second-order overlap band

やりたいこと: 中心の波長(625 nm)の回折角を格子の式で解いた値と比べ、2 次で帯域に重なる波長が λ_min/2 〜 λ_max/2 = 250–375 nm であることを確かめる。
Task: The centre wavelength (625 nm) diffraction angle matches the grating equation, and the band overlapped in second order is lambda_min/2 to lambda_max/2 = 250–375 nm.

```python
import math
import gratingspec

D = gratingspec.czerny_turner_design()
d_nm = 1e6 / 1200.0
beta_c = math.degrees(math.asin(625.0 / d_nm - math.sin(math.radians(9.0))))
assert D["center_wavelength_nm"] == 625.0
print(D["center_wavelength_nm"], round(D["beta_center_deg"], 4), D["second_order_band_nm"])   # 625.0 36.4104 (250.0, 375.0)
assert abs(D["beta_center_deg"] - beta_c) < 1e-9
assert D["second_order_band_nm"] == (500.0 / 2, 750.0 / 2)
```

## 関連 / Related

- [grating_dispersion](grating_dispersion.md)
- [spectrometer_bandpass](spectrometer_bandpass.md)
