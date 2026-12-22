# light_section_rig — 幾何の分かった光切断の装置(カメラ + レーザーの面) / A light-section rig with known geometry

op: `lightsection.light_section_rig` · 例 2 本 / 2 examples

世界座標: X = 光条に沿う向き、Y = 走査の向き、Z = 上。レーザーの面は Y = 0。カメラは光の面から `theta_deg` 傾いた向きから距離 `standoff_mm` で原点を見る。返り値は `K`(内部行列、主点は画像の中心)、`R`・`t`(世界 → カメラ、X_c = R X_w + t)、カメラ座標の光の面 `plane_normal`・`plane_d`(n·X_c = d)など。
World: X along the line, Y the scan direction, Z up; the laser plane is Y = 0. The camera looks at the origin from `standoff_mm`, tilted `theta_deg` from the laser plane. Returns `K` (principal point at the image centre), `R`, `t` (world → camera, X_c = R X_w + t), and the laser plane in camera coordinates `plane_normal`, `plane_d` (n·X_c = d).

## カメラの位置と角度を幾何で検算 / Check the camera position and angle geometrically

やりたいこと: カメラの中心 −Rᵀt が原点から `standoff_mm` の所にあり、カメラの光軸と光の面(Y = 0)のなす角が `theta_deg` であることを確かめる。中心の符号付き座標と右手系の回転 det R = +1 も検査する。
Task: The camera centre -R^T t is `standoff_mm` from the origin, and the angle between the optical axis and the laser plane (Y = 0) is `theta_deg`. Check the signed camera centre and the right-handed rotation det R = +1.

```python
import math
import numpy as np
import lightsection

rig = lightsection.light_section_rig(theta_deg=30.0, standoff_mm=200.0, focal_px=2000.0, image_shape=(480, 640))
R, t = rig["R"], rig["t"]
assert R.shape == (3, 3) and t.shape == (3,)
centre = -R.T @ t                                   # カメラの中心(世界)/ camera centre in world
axis = R.T @ np.array([0.0, 0.0, 1.0])              # 光軸の向き(世界)/ optical axis in world
tilt = math.degrees(math.asin(abs(axis[1])))         # 面 Y = 0 からの傾き / tilt from the plane Y = 0
print(np.round(centre, 6), round(tilt, 9))
theta = math.radians(30.0)
expected_centre = [0.0, -200.0 * math.sin(theta), 200.0 * math.cos(theta)]
assert np.allclose(centre, expected_centre, rtol=0, atol=1e-9)
assert abs(tilt - 30.0) < 1e-9
assert abs(np.linalg.det(R) - 1.0) < 1e-12
assert np.allclose(R @ R.T, np.eye(3), rtol=0, atol=1e-12)   # 回転行列 / a rotation
```

## 光の面の上の点は面の式を満たす / Points on the laser plane satisfy the plane equation

やりたいこと: 世界の Y = 0 の点をカメラ座標に移すと、返された面の式 n·X_c = d を 1e-12 で満たすこと、主点が画像の中心 ((W−1)/2, (H−1)/2) にあることを確かめる。
Task: World points with Y = 0, moved to camera coordinates, satisfy the returned plane n·X_c = d to 1e-12, and the principal point is the image centre ((W-1)/2, (H-1)/2).

```python
import numpy as np
import lightsection

rig = lightsection.light_section_rig(theta_deg=25.0, standoff_mm=150.0, focal_px=1800.0, image_shape=(400, 600))
pts = np.column_stack([np.linspace(-5, 5, 7), np.zeros(7), np.linspace(-2, 3, 7)])   # Y = 0 の点
Xc = pts @ rig["R"].T + rig["t"]
residual = Xc @ rig["plane_normal"] - rig["plane_d"]
print(float(np.max(np.abs(residual))))
assert np.max(np.abs(residual)) < 1e-12
assert rig["K"][0, 2] == (600 - 1) / 2 and rig["K"][1, 2] == (400 - 1) / 2
```

## 関連 / Related

- [light_section_render](light_section_render.md)
- [light_section_profile](light_section_profile.md)
