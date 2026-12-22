# light_section_profile — 光条の中心を三角測量で 3-D の点に / Triangulate line centres into 3-D points

op: `lightsection.light_section_profile` · 例 2 本 / 2 examples

有効な中心ごとに視線 K⁻¹(u, v, 1) と光の面の交点を返す (N, 3)。装置が R, t を持てば世界座標(Z = 高さ)。中心は `laser_line_center_*` の表をそのまま渡す。
Returns (N, 3) points, one per valid centre: the viewing ray K^-1 (u, v, 1) intersected with the laser plane. In world coordinates (Z = height) when the rig carries R, t. Pass the table of a `laser_line_center_*` op as is.

## 段と溶接ビードの断面が真の高さで戻る / A step with a weld bead comes back at its true heights

やりたいこと: 段(幅 10 mm、高さ 2 mm)と溶接ビード(高さ 0.8 mm のガウス)の断面を描き、ガウスの当てはめで中心を取って三角測量すると、描いた断面の高さに 1e-9 mm で戻り、点が光の面(Y = 0)の上にあることを確かめる。
Task: Render a 10 mm-wide, 2 mm step plus a 0.8 mm Gaussian weld bead, find centres by Gaussian fit and triangulate: the heights match the rendered profile to 1e-9 mm and the points lie on the laser plane (Y = 0).

```python
import numpy as np
import lightsection

rig = lightsection.light_section_rig(30.0, 200.0, 2000.0, (480, 640))
x = np.linspace(-15.0, 15.0, 601)
h = np.where(np.abs(x) < 5.0, 2.0, 0.0) + 0.8 * np.exp(-x * x / 2.0)   # 真の断面 / true profile

centers = lightsection.laser_line_center_gauss(lightsection.light_section_render(rig, np.column_stack([x, h])))
P = lightsection.light_section_profile(centers, rig)
err = P[:, 2] - np.interp(P[:, 0], x, h)
print(P.shape, float(np.max(np.abs(err))))           # (300, 3), error about 3e-14 mm
assert P.shape[0] == 300
assert np.max(np.abs(P[:, 1])) < 1e-9
assert np.max(np.abs(err)) < 1e-9
```

## 画素の面積で積分した光条と重心でも同じ / Pixel-integrated line with the centroid gives the same heights

やりたいこと: 画素の面積で積分した光条(`sampling="pixel"`)を重心で読んでも、箱で平均した重心は動かないので、高さは真値に 1e-9 mm で戻る。
Task: With the pixel-area integrated line (`sampling="pixel"`) read by the centroid, the box average does not move the centroid, so the heights still match to 1e-9 mm.

```python
import numpy as np
import lightsection

rig = lightsection.light_section_rig(30.0, 200.0, 2000.0, (480, 640))
x = np.linspace(-15.0, 15.0, 601)
h = 1.0 + 0.3 * np.sin(x / 2.0)                        # なだらかな面 / a gentle surface
image = lightsection.light_section_render(rig, np.column_stack([x, h]), sampling="pixel")
P = lightsection.light_section_profile(lightsection.laser_line_center_centroid(image), rig)
err = P[:, 2] - np.interp(P[:, 0], x, h)
print(P.shape, float(np.max(np.abs(err))))
assert P.shape[0] > 250
assert np.max(np.abs(err)) < 1e-9
```

## 関連 / Related

- [light_section_rig](light_section_rig.md)
- [light_section_render](light_section_render.md)
- [laser_line_center_gauss](laser_line_center_gauss.md)
- [laser_line_center_centroid](laser_line_center_centroid.md)
- [triangulation_speckle_limit](triangulation_speckle_limit.md)
