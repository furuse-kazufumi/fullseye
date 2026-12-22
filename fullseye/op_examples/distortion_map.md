# distortion_map — 歪曲(実際の主光線の像高と近軸の像高の差)と補正の格子 / Distortion: real versus paraxial chief-ray height, and the remap grid

op: `lensimage.distortion_map` · 例 2 本 / 2 examples

画角ごとに実際の主光線の像高 `r_real` と理想の像高 `f·tanθ`(有限の物体では `m·H`)を比べ、`distortion_pct = (r_real − r_ideal)/r_ideal·100`(負 = 樽型)。半径の多項式を当てはめて、検出器の画素ごとの理想の画像の座標 `grid_rows` / `grid_cols` も返す。/ Negative distortion is barrel; also returns an inverse remap grid.

## 前絞りの単レンズの歪曲は 3 次の −S_V/(2H) / A front-stopped singlet's distortion follows the third-order −S_V/(2H)

やりたいこと: レンズの 20 mm 前に絞りを置いた平凸レンズで、画角 5° と 10° の歪曲(%)を Seidel の S_V から出した 3 次の値 −S_V/(2H)·(tanθ/tanθ_max)² と突き合わせる(H はラグランジュ不変量、θ_max は系の画角 10°)。
Task: For a plano-convex lens with the stop 20 mm in front, compare the distortion at 5° and 10° with the third-order −S_V/(2H)·(tanθ/tanθ_max)² from the Seidel sum (H the Lagrange invariant at the system field of 10°).

```python
import numpy as np
import lensimage
import raytrace as RT

system = RT.lens_system([{"R": float("inf"), "t": 20.0, "n": 1.0, "ap": 3.0},   # 絞り / stop
                         {"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=10.0)
d = lensimage.distortion_map(system, image_size=(256, 256), pixel_pitch_um=5.5, fields=[5.0, 10.0])
sd = RT.seidel_coefficients(system)                  # 系の画角 10° で / at the system field of 10°
third_10 = -sd["total"]["S_V"] / (2.0 * sd["lagrange"]) * 100.0      # % at 10°
third_5 = third_10 * (np.tan(np.radians(5.0)) / np.tan(np.radians(10.0))) ** 2
print(d["distortion_pct"], third_5, third_10)        # 約 -0.30 % と -1.25 %(樽型 / barrel)
assert len(d["distortion_pct"]) == 2
assert d["distortion_pct"][1] < 0                    # 前絞りの正レンズは樽型 / barrel
assert abs(d["distortion_pct"][0] - third_5) / abs(third_5) < 0.02
assert abs(d["distortion_pct"][1] - third_10) / abs(third_10) < 0.02
```

## 理想の像高は f·tanθ、実際の像高は主光線 / The ideal height is f·tanθ and the real one is the chief ray

やりたいこと: 同じ系で、返った `r_ideal_mm` が f·tanθ、`r_real_mm` が chief_ray の像高と一致する事を確かめる(2 つの op の突き合わせ)。
Task: In the same system check that `r_ideal_mm` is f·tanθ and `r_real_mm` is chief_ray's image height (two ops cross-checked).

```python
import numpy as np
import lensimage
import raytrace as RT

system = RT.lens_system([{"R": float("inf"), "t": 20.0, "n": 1.0, "ap": 3.0},
                         {"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=10.0)
fields = [2.0, 6.0, 10.0]
d = lensimage.distortion_map(system, fields=fields)
efl = RT.paraxial_trace(system)["efl"]
print(d["distortion_pct"])                           # 約 -0.05, -0.44, -1.25 %(樽型 / barrel)
assert len(d["r_real_mm"]) == 3
for k, th in enumerate(fields):
    assert abs(d["r_ideal_mm"][k] - efl * np.tan(np.radians(th))) < 1e-9
    assert abs(d["r_real_mm"][k] - RT.chief_ray(system, field=th)["image_y"]) < 1e-9
    pct = (d["r_real_mm"][k] - d["r_ideal_mm"][k]) / d["r_ideal_mm"][k] * 100.0
    assert abs(d["distortion_pct"][k] - pct) < 1e-9
assert d["distortion_pct"][2] < d["distortion_pct"][1] < d["distortion_pct"][0] < 0   # 樽型は画角とともに増す / barrel grows with the field
```

## 関連 / Related

- [chief_ray](chief_ray.md)
- [seidel_coefficients](seidel_coefficients.md)
