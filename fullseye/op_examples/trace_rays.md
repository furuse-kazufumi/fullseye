# trace_rays — 実光線を処方に通して像面まで追う / Trace real rays through a prescription to the image plane

op: `raytrace.trace_rays` · 例 3 本 / 3 examples

`origins`(N,3)と `directions`(N,3)を物体側で与える(mm、z は第 1 面の頂点から、`z < 0` がレンズの前)。返り値: `points`(N, 面数+2, 3: 出発点・各面・像面)・`dirs`・`opl`(光路長)・`valid`(外れ・けられ・全反射は False)・`image_z`(最後の頂点から像面)。/ Returns per-ray polylines, directions, optical path and a validity flag.

## 光軸すれすれの光線は近軸の焦点に集まる / A ray close to the axis lands on the paraxial focus

やりたいこと: 平凸レンズに光軸から 0.01 mm の平行光線を入れ、実光線の行き先が近軸追跡の焦点(BFL)と一致する事を確かめる(近軸と実光線の近軸極限の一致)。
Task: Send a ray parallel to the axis at 0.01 mm height and check that it crosses the axis at the paraxial focus (the real trace in its paraxial limit).

```python
import numpy as np
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
tr = RT.trace_rays(system, np.array([[0.0, 0.01, -10.0]]), np.array([[0.0, 0.0, 1.0]]))
hit = tr["points"][0, -1]                            # 像面での (x, y, z) / point on the image plane
bfl = RT.paraxial_trace(system)["bfl"]
print(hit, tr["image_z"], bfl)
assert tr["valid"][0]
assert abs(tr["image_z"] - bfl) < 1e-9               # 像面は近軸の焦点に置かれる / image plane at the paraxial focus
assert abs(hit[1]) < 1e-8                            # 3 次の残りは 0.01^3 で 1e-10 mm 程度 / third-order residue ~1e-10 mm
```

## 縁の光線の横収差は 3 次の閉形式に合う / The marginal ray's transverse aberration matches third order

やりたいこと: 高さ 5 mm の平行光線の像面での外れ(球面収差の横収差)を、Seidel の S_I から求めた 3 次の値 −S_I/(2u') と突き合わせる。
Task: Compare the image-plane miss of a 5 mm-high parallel ray (transverse spherical aberration) with the third-order value −S_I/(2u') from the Seidel sum.

```python
import numpy as np
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 5.0},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
tr = RT.trace_rays(system, np.array([[0.0, 5.0, -10.0]]), np.array([[0.0, 0.0, 1.0]]))
ta_real = tr["points"][0, -1, 1]                     # 実光線の横収差 (mm) / real transverse aberration
p = RT.paraxial_trace(system)
s1 = RT.seidel_coefficients(system)["total"]["S_I"]  # 絞りの縁 (y = 5) での S_I / at the stop edge
ta_3rd = -s1 / (2.0 * p["na_image"])                 # 3 次の横収差 / third-order transverse aberration
print(ta_real, ta_3rd)                               # 約 -0.0137 mm(収差不足の球面収差 / undercorrected)
assert ta_real < 0 and ta_3rd < 0
assert abs(ta_real - ta_3rd) / abs(ta_3rd) < 0.02    # 高次の分だけ違う / differs only by higher orders
```

## 平面の第 1 面でスネルの法則 / Snell's law at a flat first surface

やりたいこと: 平らな入射面を持つレンズに 10° 傾いた光線を入れ、面を通った後の向きが n1 sinθ1 = n2 sinθ2 を満たす事を確かめる。
Task: Send a ray at 10° onto a lens whose first surface is flat and check n1 sinθ1 = n2 sinθ2 after it.

```python
import numpy as np
import raytrace as RT

n = RT.refractive_index("N-BK7")
system = RT.lens_system([{"R": float("inf"), "t": 5.0, "n": "N-BK7", "ap": 12.5},
                         {"R": -(n - 1.0) * 100.0, "t": None, "n": 1.0, "k": -n * n}], stop=0)
th = np.radians(10.0)
tr = RT.trace_rays(system, np.array([[0.0, 0.0, -1.0]]), np.array([[0.0, np.sin(th), np.cos(th)]]))
d_glass = tr["dirs"][0, 1]                           # 第 1 面の後ろ(ガラスの中)の向き / direction inside the glass
print(d_glass[1], np.sin(th) / n)
assert tr["valid"][0]
assert abs(d_glass[1] - np.sin(th) / n) < 1e-12      # 真値: スネルの法則(面の法線 = z 軸)/ ground truth: Snell
assert abs(np.linalg.norm(d_glass) - 1.0) < 1e-12
```

## 関連 / Related

- [paraxial_trace](paraxial_trace.md)
- [chief_ray](chief_ray.md)
- [ray_fan](ray_fan.md)
- [seidel_coefficients](seidel_coefficients.md)
