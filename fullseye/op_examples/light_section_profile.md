# light_section_profile — 光条の中心を三角測量で 3-D の点に / Triangulate line centres into 3-D points

op: `lightsection.light_section_profile` · 例 2 本 / 2 examples

有効な中心ごとに視線 K⁻¹(u, v, 1) と光の面の交点を返す (N, 3)。装置が R, t を持てば世界座標(Z = 高さ)。中心は `laser_line_center_*` の表をそのまま渡す。
Returns (N, 3) points, one per valid centre: the viewing ray K^-1 (u, v, 1) intersected with the laser plane. In world coordinates (Z = height) when the rig carries R, t. Pass the table of a `laser_line_center_*` op as is.

## 段と溶接ビードの断面が真の高さで戻る / A step with a weld bead comes back at its true heights

やりたいこと: 段(幅 10 mm、高さ 2 mm)と溶接ビード(高さ 0.8 mm のガウス)の断面を描き、ガウスの当てはめで中心を取って三角測量すると、描いた断面の高さに 1e-9 mm で戻る。ピンホールの投影式から符号付きの X 座標も求め、点が光の面(Y = 0)の上にあることを確かめる。
Task: Render a 10 mm-wide, 2 mm step plus a 0.8 mm Gaussian weld bead, find centres by Gaussian fit and triangulate: check heights and signed X coordinates against the pinhole projection to 1e-9 mm, with points on the laser plane (Y = 0).

```python
import numpy as np
import lightsection

rig = lightsection.light_section_rig(30.0, 200.0, 2000.0, (480, 640))
x = np.linspace(-15.0, 15.0, 601)
h = np.where(np.abs(x) < 5.0, 2.0, 0.0) + 0.8 * np.exp(-x * x / 2.0)   # 真の断面 / true profile

centers = lightsection.laser_line_center_gauss(lightsection.light_section_render(rig, np.column_stack([x, h])))
P = lightsection.light_section_profile(centers, rig)
assert P.shape == (300, 3)
# 装置の入力値からピンホール投影を計算 / Project from the nominal rig inputs.
cos_theta = np.cos(np.deg2rad(30.0))
depth = 200.0 - h * cos_theta
u = 319.5 + 2000.0 * x / depth
v = 239.5 - 1000.0 * h / depth
cols = np.arange(int(np.ceil(u[0])), int(np.floor(u[-1])) + 1)
rows = np.interp(cols, u, v)
# 光面 Y = 0 で投影式を解く / Invert the projection on the plane Y = 0.
offset = 239.5 - rows
true_h = 200.0 * offset / (1000.0 + offset * cos_theta)
true_x = (cols - 319.5) * (200.0 - true_h * cos_theta) / 2000.0
expected = np.column_stack([true_x, np.zeros_like(true_x), true_h])
assert np.allclose(P, expected, rtol=0, atol=1e-9)
print(P.shape, float(np.max(np.abs(P - expected))))
```

## 画素の面積で積分した光条と重心でも同じ / Pixel-integrated line with the centroid gives the same heights

やりたいこと: 無雑音・背景なしで σ = 1.5 画素の光条を面積積分し、画素値をガウスの積分と比べる。この条件で離散重心からの断面は 1e-9 mm 以内に戻る。連続な箱平均は重心を保存するが、画素中心を使う離散重心には細い光条で標本化誤差が生じる。
Task: Integrate a line with σ = 1.5 px, zero noise and zero background, and check the pixel values against the Gaussian integral. Under these conditions the discrete centroid recovers the profile within 1e-9 mm. Continuous box averaging preserves the centroid. A discrete centroid taken at pixel centres incurs sampling error on narrow lines.

```python
import numpy as np
from scipy.special import ndtr
import lightsection

rig = lightsection.light_section_rig(30.0, 200.0, 2000.0, (480, 640))
x = np.linspace(-15.0, 15.0, 601)
h = 1.0 + 0.3 * np.sin(x / 2.0)                        # なだらかな面 / a gentle surface
image = lightsection.light_section_render(rig, np.column_stack([x, h]), sampling="pixel")
P = lightsection.light_section_profile(lightsection.laser_line_center_centroid(image), rig)
assert P.shape == (301, 3)
assert image.shape == (480, 640)
# 装置の入力値からピンホール投影を計算 / Project from the nominal rig inputs.
cos_theta = np.cos(np.deg2rad(30.0))
depth = 200.0 - h * cos_theta
u = 319.5 + 2000.0 * x / depth
v = 239.5 - 1000.0 * h / depth
cols = np.arange(int(np.ceil(u[0])), int(np.floor(u[-1])) + 1)
rows = np.interp(cols, u, v)
sigma = 1.5
dy = np.arange(480)[:, None] - rows
expected_pixels = sigma * np.sqrt(2 * np.pi) * (ndtr((dy + 0.5) / sigma) - ndtr((dy - 0.5) / sigma))
assert np.all(image >= 0)
assert np.allclose(image[:, cols], expected_pixels, rtol=0, atol=1e-12)
# 光面 Y = 0 で投影式を解く / Invert the projection on the plane Y = 0.
offset = 239.5 - rows
true_h = 200.0 * offset / (1000.0 + offset * cos_theta)
true_x = (cols - 319.5) * (200.0 - true_h * cos_theta) / 2000.0
expected = np.column_stack([true_x, np.zeros_like(true_x), true_h])
assert np.allclose(P, expected, rtol=0, atol=1e-9)
print(P.shape, float(np.max(np.abs(P - expected))))
```

## 関連 / Related

- [light_section_rig](light_section_rig.md)
- [light_section_render](light_section_render.md)
- [laser_line_center_gauss](laser_line_center_gauss.md)
- [laser_line_center_centroid](laser_line_center_centroid.md)
- [triangulation_speckle_limit](triangulation_speckle_limit.md)
