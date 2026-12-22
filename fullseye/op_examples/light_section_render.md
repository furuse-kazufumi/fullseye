# light_section_render — 断面に当たった光条をカメラから見た像 / Image of the laser line on a profile seen by the rig's camera

op: `lightsection.light_section_render` · 例 2 本 / 2 examples

`profile` は光の面(Y = 0)の上の断面 `(x_mm, h_mm)` の (K, 2) の並び(x は単調増加)。列ごとに断面の像の行を補間して、行の向きに σ = `line_sigma_px` のガウスの光条を描く。影・相互反射・ぼけは入れない。
`profile` is the (K, 2) cross-section `(x_mm, h_mm)` on the laser plane (x increasing). Per column the profile's image row is interpolated and a Gaussian line of sigma = `line_sigma_px` is drawn along the rows. No shadows, inter-reflections or defocus.

## 平らな面の光条は画像の中央の行 / A flat surface images on the centre row

やりたいこと: 高さ 0 の平面はカメラの見ている原点を通るので、光条の中心は主点の行 (H − 1)/2 = 239.5 にくる。中心は numpy の重心で独立に数える。
Task: The flat surface at height 0 passes through the origin the camera looks at, so the line sits on the principal row (H - 1)/2 = 239.5; the centre is counted independently with a numpy centroid.

```python
import numpy as np
import lightsection

rig = lightsection.light_section_rig(30.0, 200.0, 2000.0, (480, 640))
x = np.linspace(-15.0, 15.0, 601)
image = lightsection.light_section_render(rig, np.column_stack([x, np.zeros_like(x)]), line_sigma_px=1.5)

assert image.shape == (480, 640)
col = image[:, 320]                                   # 中央の列 / the centre column
rows = np.arange(480)
expected = np.exp(-0.5 * ((rows - 239.5) / 1.5) ** 2)
assert np.all((0 <= col) & (col <= 1))
assert np.allclose(col, expected, rtol=0, atol=1e-12)
centroid = float((rows * col).sum() / col.sum())
print(image.shape, round(centroid, 9))               # (480, 640) 239.5
assert abs(centroid - (480 - 1) / 2) < 1e-9
```

## 高さ 2 mm の面の行をピンホールの投影で検算 / The row of a 2 mm-high surface against a pinhole projection

やりたいこと: 高さ 2 mm の平面の光条の行を、装置の K・R・t でピンホールの投影 v = f_y Y_c / Z_c + c_y を手で計算した値と比べる(高さが上がると光条は画像の上へ)。
Task: Compare the line row of a 2 mm-high plane with a hand pinhole projection v = f_y Y_c / Z_c + c_y using the rig's K, R, t (a higher surface moves the line up the image).

```python
import numpy as np
import lightsection

rig = lightsection.light_section_rig(30.0, 200.0, 2000.0, (480, 640))
h = 2.0
x = np.linspace(-15.0, 15.0, 601)
image = lightsection.light_section_render(rig, np.column_stack([x, np.full_like(x, h)]))

col = image[:, 320]
rows = np.arange(image.shape[0])
centroid = float((rows * col).sum() / col.sum())

Xc = rig["R"] @ np.array([0.0, 0.0, h]) + rig["t"]       # 点 (0, 0, h) をカメラ座標へ
v_pinhole = rig["K"][1, 1] * Xc[1] / Xc[2] + rig["K"][1, 2]
print(round(centroid, 6), round(v_pinhole, 6))          # 229.412641 both
assert v_pinhole < 239.5                                 # 上へ / upward
assert abs(centroid - v_pinhole) < 1e-6
```

## 関連 / Related

- [light_section_rig](light_section_rig.md)
- [light_section_profile](light_section_profile.md)
- [laser_line_center_gauss](laser_line_center_gauss.md)
