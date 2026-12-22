# czerny_turner_design — Czerny–Turner 分光器の 1 次設計 / First-order design of a Czerny–Turner spectrometer

op: `gratingspec.czerny_turner_design` · 例 2 本 / 2 examples

平面の格子と 2 枚の凹面鏡。帯域の両端が検出器の両端に乗るカメラの焦点距離、コマを消す軸外し角(Shafer の条件)、波長 → 検出器の位置の写像 x = f tan(β − β_c) を返す。返り値の表は `spectrometer_bandpass` などがそのまま受ける。
Plane grating plus two concave mirrors. Returns the camera focal length that puts the band edges on the detector ends, the coma-free off-axis angle (Shafer's condition) and the wavelength → detector position map x = f tan(beta - beta_c). The table feeds `spectrometer_bandpass` and related ops directly.

## 帯域が検出器にちょうど乗る / The band fits the detector exactly

やりたいこと: 500–750 nm を 28.672 mm の検出器に並べる設計で、帯域の両端の位置の差が検出器の長さに等しく、カメラの焦点距離の線形近似が f = L d cos β_c/(m Δλ)(Feng 2021 の式 16)、鏡の曲率半径が 2f であることを確かめる。
Task: Spreading 500–750 nm over a 28.672 mm detector: the band edges are one detector length apart, the linear camera focal length is f = L d cos beta_c/(m Δlambda) (Feng 2021, eq. 16), and the mirror radii are 2f.

```python
import math
import gratingspec

D = gratingspec.czerny_turner_design(groove_density_per_mm=1200.0, wavelength_min_nm=500.0, wavelength_max_nm=750.0,
                                     incidence_deg=9.0, collimator_f_mm=52.083, detector_length_mm=28.672)
lo, hi = D["detector_coverage_mm"]
print(round(D["camera_f_mm"], 3), round(hi - lo, 6))      # 74.767 28.672

d_nm = 1e6 / 1200.0
f_linear = 28.672 * d_nm * math.cos(math.radians(D["beta_center_deg"])) / (1 * 250.0)
assert abs((hi - lo) - 28.672) < 1e-9
assert abs(D["camera_f_linear_mm"] - f_linear) < 1e-9
assert abs(D["mirror_radii_mm"][0] - 2 * 52.083) < 1e-12 and abs(D["mirror_radii_mm"][1] - 2 * D["camera_f_mm"]) < 1e-9
```

## 中心の回折角と 2 次で重なる帯域 / Centre diffraction angle and the second-order overlap band

やりたいこと: 中心の波長(625 nm)の回折角を格子の式で解いた値と比べ、2 次で帯域に重なる波長が λ_min/2 〜 λ_max/2 = 250–375 nm であることを確かめる。
Task: The centre wavelength (625 nm) diffraction angle matches the grating equation, and the band overlapped in second order is lambda_min/2 to lambda_max/2 = 250–375 nm.

```python
import math
import gratingspec

D = gratingspec.czerny_turner_design()
d_nm = D["groove_spacing_nm"]
beta_c = math.degrees(math.asin(D["center_wavelength_nm"] / d_nm - math.sin(math.radians(D["incidence_deg"]))))
print(D["center_wavelength_nm"], round(D["beta_center_deg"], 4), D["second_order_band_nm"])   # 625.0 36.4104 (250.0, 375.0)
assert abs(D["beta_center_deg"] - beta_c) < 1e-9
assert D["second_order_band_nm"] == (500.0 / 2, 750.0 / 2)
```

## 関連 / Related

- [grating_dispersion](grating_dispersion.md)
- [spectrometer_bandpass](spectrometer_bandpass.md)
