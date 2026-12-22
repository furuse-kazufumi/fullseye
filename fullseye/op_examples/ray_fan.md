# ray_fan — 光線収差図(ray fan) / Transverse ray-aberration fan

op: `raytrace.ray_fan` · 例 2 本 / 2 examples

瞳の 1 本の直径(`axis="y"` はメリジオナル、`"x"` はサジタル)に沿った光線の、主光線からの像面での外れ。返り値 `(n, 2)`: 列 0 は規格化した瞳の座標(−1〜1)、列 1 は外れ(mm)。けられた光線は NaN。/ Column 0 is the normalised pupil coordinate, column 1 the image-plane displacement from the chief ray (mm); NaN where vignetted.

## 球面収差の 3 次の形(ρ³)と大きさ / Third-order spherical aberration: the ρ³ shape and its size

やりたいこと: 絞りを小さく(半径 2 mm)した平凸レンズの光線収差図が、縁で −S_I/(2u')、半分の高さでその 1/8(ρ³)になる事を確かめる。
Task: For a plano-convex lens stopped to 2 mm, check the fan is −S_I/(2u') at the edge and 1/8 of that at half the pupil (ρ³).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 2.0},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
fan = RT.ray_fan(system, field=0.0, n=21, axis="y")
assert fan.shape == (21, 2) and fan[0, 0] == -1.0 and fan[-1, 0] == 1.0
edge, half = fan[-1, 1], fan[15, 1]                  # ρ = 1 と ρ = 0.5 / at rho = 1 and 0.5
s1 = RT.seidel_coefficients(system)["total"]["S_I"]
third = -s1 / (2.0 * RT.paraxial_trace(system)["na_image"])   # 3 次の真値 / third-order ground truth
print(fan[15, 0], edge, third)                       # 約 -0.00087 mm
assert abs(edge - third) / abs(third) < 0.005
assert abs(half / edge - 0.5 ** 3) < 0.002           # ρ³ の形 / cubic in the pupil coordinate
assert abs(fan[10, 1]) < 1e-12                       # 瞳の中心 = 主光線 / pupil centre is the chief ray
```

## 放物面鏡は軸上で収差なし / A paraboloid mirror has no aberration on axis

やりたいこと: 放物面鏡(f/2)の軸上の光線収差図が、瞳の全体でほぼ 0 になる事を確かめる(放物面は無限遠の軸上点を完全に結像する)。
Task: Check that the on-axis fan of an f/2 paraboloid is zero over the whole pupil (a paraboloid images an infinitely distant axial point perfectly).

```python
import numpy as np
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 25.0, "mirror": True}], stop=0)
for axis in ("y", "x"):
    fan = RT.ray_fan(mirror, field=0.0, n=21, axis=axis)
    assert fan.shape == (21, 2) and np.isfinite(fan[:, 1]).sum() == 21   # けられ無し / nothing vignetted
    print(axis, np.abs(fan[:, 1]).max())
    assert np.abs(fan[:, 1]).max() < 1e-9            # 真値: 無収差 / ground truth: stigmatic
```

## 関連 / Related

- [trace_rays](trace_rays.md)
- [seidel_coefficients](seidel_coefficients.md)
- [spot_diagram](spot_diagram.md)
