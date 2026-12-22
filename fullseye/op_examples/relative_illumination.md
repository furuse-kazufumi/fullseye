# relative_illumination — 周辺光量の自然な低下(cos⁴ 則) / Natural vignetting (cosine-fourth law)

op: `optics.relative_illumination` · 例 3 本 / 3 examples

像面照度の比 `E(θ)/E(0) = cos(θ)^exponent` を 0〜`half_angle_deg` で `samples` 点。返り値は `(samples, 2)`: 列 0 が画角 [deg]、列 1 が相対照度。`exponent` は理想の対称レンズで 4、瞳収差のあるレンズや像側テレセントリックでは 3 に近い。機械的なケラレは含まない。
Relative image-plane illuminance `E(θ)/E(0) = cos(θ)^exponent` at `samples` field angles from 0 to `half_angle_deg`. Returns `(samples, 2)`: column 0 the field angle in degrees, column 1 the relative illuminance. `exponent` is 4 for the ideal symmetric lens and nearer 3 with pupil aberration or image-side telecentricity. Mechanical vignetting is not included.

## cos⁴ 則の基準点 / Reference points of the cosine-fourth law

やりたいこと: 画角 0〜60° を 15° 刻みで求め、45° で 1/4、60° で 1/16 になることを確かめる。
Task: Sample 0–60° in 15° steps and check the relative illuminance is 1/4 at 45° and 1/16 at 60°.

```python
import numpy as np
import optics as O

ri = O.relative_illumination(half_angle_deg=60.0, samples=5)
print(ri)                                            # 0, 15, 30, 45, 60 deg
# 真値: cos⁴45° = 1/4、cos⁴60° = 1/16、軸上で 1 / Ground truth
assert ri.shape == (5, 2) and np.allclose(ri[:, 0], [0, 15, 30, 45, 60])
assert ri[0, 1] == 1.0
assert abs(ri[3, 1] - 0.25) < 1e-15 and abs(ri[4, 1] - 1.0 / 16.0) < 1e-15
```

## カメラの隅の暗さを見積もる / Estimate how dark the image corners are

やりたいこと: 焦点距離 8 mm のレンズと 2/3 型センサ(8.8 × 6.6 mm、対角 11 mm)で、隅の画角と相対照度を求める。
Task: For an 8 mm lens on a 2/3-inch sensor (8.8 × 6.6 mm, 11 mm diagonal), find the corner field angle and its relative illuminance.

```python
import math
import optics as O

f_mm, half_diag_mm = 8.0, math.hypot(8.8, 6.6) / 2          # 5.5 mm
theta = math.degrees(math.atan(half_diag_mm / f_mm))         # 隅の画角 / corner field angle
ri = O.relative_illumination(half_angle_deg=theta, samples=2)
corner = ri[-1, 1]
print(round(theta, 2), "deg", round(corner, 4))             # 34.51 deg 0.4611
# 真値: cos⁴θ = (f² / (f² + r²))² / Ground truth: cos⁴θ written with the sensor geometry
assert abs(corner - (f_mm ** 2 / (f_mm ** 2 + half_diag_mm ** 2)) ** 2) < 1e-14
```

## 90° は断る / 90° is refused

やりたいこと: 半画角 90° では照度が厳密に 0 になり比が意味を持たないので断ること、指数 3 の曲線が cos³ になることを確かめる。
Task: Check that a 90° half angle (illuminance exactly 0, ratio meaningless) is refused, and that exponent 3 gives cos³.

```python
import numpy as np
import optics as O

try:
    O.relative_illumination(half_angle_deg=90.0)
    refused = False
except ValueError as e:
    refused = True
    print(e)
ri3 = O.relative_illumination(half_angle_deg=40.0, samples=9, exponent=3.0)
# 真値: cos³θ / Ground truth
assert refused
assert np.abs(ri3[:, 1] - np.cos(np.radians(ri3[:, 0])) ** 3).max() < 1e-15 and len(ri3) == 9
```

## 関連 / Related

- [irradiance_map](irradiance_map.md)
- [illumination_uniformity](illumination_uniformity.md)
