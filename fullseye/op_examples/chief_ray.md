# chief_ray — 主光線(絞りの中心を通る光線)を追う / Trace the chief ray through the stop centre

op: `raytrace.chief_ray` · 例 2 本 / 2 examples

1 つの画角(遠い物体なら度、近い物体なら mm、+y 方向)の主光線を追う。返り値: `image_x` / `image_y`(像面での位置 mm)・`valid`・`points`(面数+2, 3)・`dirs`・`opl`。/ Fields are along +y; returns the image-plane position and the polyline.

## 主光線の像高はほぼ f·tanθ / The chief-ray image height is close to f·tanθ

やりたいこと: 平凸レンズ(f = 100 mm、絞りは第 1 面)で画角 5° の主光線の像高を求め、歪曲の無い像高 f·tanθ と突き合わせる。
Task: Image height of the 5° chief ray through a plano-convex f = 100 mm lens (stop on the first surface), against the distortion-free f·tanθ.

```python
import numpy as np
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
c = RT.chief_ray(system, field=5.0)
ideal = RT.paraxial_trace(system)["efl"] * np.tan(np.radians(5.0))
print(c["image_y"], ideal)                           # 8.7482 mm と 8.7489 mm / both about 8.75 mm
assert c["valid"] and c["image_x"] == 0.0            # 画角は +y 方向 / field along +y
assert abs(c["image_y"] - ideal) / ideal < 1e-3      # 歪曲は 0.01 % 程度 / distortion about 0.01 %
```

## 主光線は絞りの中心を通る / The chief ray passes through the stop centre

やりたいこと: レンズの 20 mm 前に絞りを置いた系で、画角 10° の主光線が絞りの面で光軸を通る(高さ 0)事を確かめる。
Task: With the stop 20 mm in front of the lens, check that the 10° chief ray crosses the axis at the stop.

```python
import numpy as np
import raytrace as RT

system = RT.lens_system([{"R": float("inf"), "t": 20.0, "n": 1.0, "ap": 3.0},   # 絞り(面 0)/ stop (surface 0)
                         {"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
c = RT.chief_ray(system, field=10.0)
at_stop = c["points"][1]                             # points[0] は出発点、[1] が面 0 / [0] start, [1] surface 0
print(at_stop)
assert c["valid"]
assert abs(at_stop[0]) < 1e-9 and abs(at_stop[1]) < 1e-9   # 真値: 絞りの中心 (0, 0) / ground truth: stop centre
d = c["dirs"][0]                                     # 入射の向きは画角 10° / incoming direction at 10°
assert abs(np.degrees(np.arctan2(d[1], d[2])) - 10.0) < 1e-9
```

## 関連 / Related

- [trace_rays](trace_rays.md)
- [distortion_map](distortion_map.md)
- [paraxial_trace](paraxial_trace.md)
