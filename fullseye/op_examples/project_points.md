# project_points — ピンホールカメラで 3D 点を画像へ投影 / Project 3D points with a pinhole camera

op: `match3d.project_points` · 例 3 本 / 3 examples

`P_cam = R @ P + t` を `u = fx·X/Z + cx`、`v = fy·Y/Z + cy` で投影し、`(uv (N, 2), depth (N,))` を返す(`uv[:, 0]` が列、`uv[:, 1]` が行)。`K` は numpy 配列 `[[fx, 0, cx], [0, fy, cy], [0, 0, 1]]`(画素単位)。カメラの後ろの点(Z ≤ 0)も捨てずに大きな u, v で返すので、`depth > 0` で呼び手が除く。
Projects `P_cam = R @ P + t` with `u = fx·X/Z + cx`, `v = fy·Y/Z + cy` and returns `(uv (N, 2), depth (N,))` (`uv[:, 0]` column, `uv[:, 1]` row). `K` is a numpy array `[[fx, 0, cx], [0, fy, cy], [0, 0, 1]]` in pixels. Points behind the camera (Z ≤ 0) are not dropped — they come back with huge u, v — so the caller filters with `depth > 0`.

## x = f·X/Z を確かめる / Check x = f·X/Z

やりたいこと: 焦点距離 16 mm・画素 3.45 µm(fx = 4637.68 px)のカメラで、距離 500 mm の点を投影し、センサ上の位置 x = f·X/Z [mm] と画素の値が一致することを確かめる。
Task: With a 16 mm lens and 3.45 µm pixels (fx = 4637.68 px), project points 500 mm away and check the pixel positions match the sensor position x = f·X/Z in mm.

```python
import numpy as np
import match3d as M3

f_mm, pitch_mm, W, H = 16.0, 3.45e-3, 2448, 2048
fx = f_mm / pitch_mm
K = np.array([[fx, 0.0, W / 2], [0.0, fx, H / 2], [0.0, 0.0, 1.0]])
P = np.array([[0.0, 0.0, 500.0], [20.0, 0.0, 500.0], [0.0, -15.0, 500.0], [30.0, 10.0, 1000.0]])   # mm
uv, depth = M3.project_points(P, K)
x_mm = f_mm * P[:, 0] / P[:, 2]                         # センサ上の位置 / position on the sensor
y_mm = f_mm * P[:, 1] / P[:, 2]
print(np.round(uv, 2))
# 真値: ピンホールの投影 x = f·X/Z を画素ピッチで割って主点を足す / Ground truth: pinhole projection
assert np.abs(uv[:, 0] - (W / 2 + x_mm / pitch_mm)).max() < 1e-9
assert np.abs(uv[:, 1] - (H / 2 + y_mm / pitch_mm)).max() < 1e-9 and np.all(depth == P[:, 2])
```

## 視野と画素の分解能 / Field of view and object-space pixel size

やりたいこと: 同じカメラで、作動距離 500 mm の視野の幅 W·p·Z/f と、1 画素が物体側で何 mm か(p·Z/f)を、視野の端の点と 1 画素ずらした点を投影して確かめる。
Task: For the same camera at a 500 mm working distance, check the field width W·p·Z/f and the object-space pixel size p·Z/f by projecting a point at the field edge and one shifted by one pixel.

```python
import math
import numpy as np
import match3d as M3

f_mm, pitch_mm, W, H, Z = 16.0, 3.45e-3, 2448, 2048, 500.0
fx = f_mm / pitch_mm
K = np.array([[fx, 0.0, W / 2], [0.0, fx, H / 2], [0.0, 0.0, 1.0]])
fov_w = W * pitch_mm * Z / f_mm                         # 視野の幅 [mm] / field width
px_mm = pitch_mm * Z / f_mm                             # 1 画素の大きさ [mm] / object-space pixel
hfov = 2 * math.degrees(math.atan(W * pitch_mm / 2 / f_mm))
uv, _ = M3.project_points(np.array([[fov_w / 2, 0.0, Z], [0.0, 0.0, Z], [px_mm, 0.0, Z]]), K)
print(round(fov_w, 2), "mm", round(px_mm * 1000, 2), "um/px", round(hfov, 2), "deg")   # 263.93 mm, 107.81 um/px
# 真値: 視野の端は画像の端(u = W)、1 画素ずらすと u が 1 増える / Ground truth: field edge → u = W; one pixel → Δu = 1
assert abs(uv[0, 0] - W) < 1e-9
assert abs((uv[2, 0] - uv[1, 0]) - 1.0) < 1e-9
```

## 姿勢を付けて投影し、後ろの点を除く / Project with a pose and drop points behind the camera

やりたいこと: カメラを y 軸まわりに 90° 回した姿勢(R, t)で投影した結果を、手で座標変換してから投影した値と比べ、カメラの後ろの点が `depth < 0` で見分けられることを確かめる。
Task: Project with a pose (R, t) rotated 90° about y, compare with transforming by hand first, and check that a point behind the camera is identified by `depth < 0`.

```python
import numpy as np
import match3d as M3

K = np.array([[800.0, 0.0, 320.0], [0.0, 800.0, 240.0], [0.0, 0.0, 1.0]])
R = np.array([[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])     # y 軸まわり −90° / about y
t = np.array([0.0, 0.0, 2.0])
P = np.array([[1.0, 0.2, 0.5], [-0.5, -0.1, 0.3], [-3.0, 0.0, 0.0]])   # 最後の点はカメラの後ろ / last is behind
uv, depth = M3.project_points(P, K, R=R, t=t)
Pc = P @ R.T + t                                       # 手で座標変換 / transform by hand
print(np.round(depth, 3), np.round(uv[:2], 3))
# 真値: 手で変換した点のピンホール投影、後ろの点は Z < 0 / Ground truth: pinhole projection of hand-transformed points
front = depth > 0
assert front.tolist() == [True, True, False]
assert np.abs(uv[front, 0] - (800 * Pc[front, 0] / Pc[front, 2] + 320)).max() < 1e-9
assert np.abs(uv[front, 1] - (800 * Pc[front, 1] / Pc[front, 2] + 240)).max() < 1e-9
```

## 関連 / Related

- [depth_of_field](depth_of_field.md)
- [gen_radial_distortion_map](gen_radial_distortion_map.md)
