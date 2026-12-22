# spot_diagram — スポットダイアグラム(像面での光線の落ちる点) / Spot diagram: where the rays land on the image plane

op: `raytrace.spot_diagram` · 例 3 本 / 3 examples

1 つの画角の光線束(六角の瞳のサンプル、`rings` 輪)の像面での位置 `(N, 2)`(mm、主光線からの相対位置)。外れ・けられた光線は除く。/ Hexapolar pupil sampling with `rings` rings; positions relative to the chief ray, missing rays dropped.

## 光線の本数は 1 + 3r(r+1) / The ray count is 1 + 3r(r+1)

やりたいこと: けられの無い系で、六角のサンプルの光線の本数が輪の数 r に対して 1 + 3r(r+1) になる事を確かめる。
Task: Without vignetting, the hexapolar sample has 1 + 3r(r+1) rays for r rings.

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
for rings in (3, 8):
    spots = RT.spot_diagram(system, field=0.0, rings=rings)
    print(rings, spots.shape)                        # (37, 2), (217, 2)
    assert spots.shape == (1 + 3 * rings * (rings + 1), 2)   # 真値: 輪 k に 6k 本 / ground truth: 6k rays on ring k
```

## 放物面鏡の軸上のスポットは点になる / On axis a paraboloid's spot collapses to a point

やりたいこと: 放物面鏡(f/2)の軸上のスポットの広がりが、数値の誤差の大きさ(1e-9 mm 未満)である事を確かめる。
Task: Check that the on-axis spot of an f/2 paraboloid is a point to within numerical precision (below 1e-9 mm).

```python
import numpy as np
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 25.0, "mirror": True}], stop=0)
spots = RT.spot_diagram(mirror, field=0.0, rings=8)
radius = np.hypot(spots[:, 0], spots[:, 1])
print(spots.shape, radius.max())
assert spots.shape == (217, 2)
assert radius.max() < 1e-9                           # 真値: 無収差 / ground truth: stigmatic
```

## 球面収差のスポットの半径は 3 次の横収差 / The spherical-aberration spot radius is the third-order transverse aberration

やりたいこと: 絞りを半径 2 mm にした平凸レンズの近軸焦点でのスポットの最大半径が、Seidel の S_I から求めた |S_I/(2u')| に合う事を確かめる。
Task: At the paraxial focus of a plano-convex lens stopped to 2 mm, the largest spot radius equals |S_I/(2u')| from the Seidel sum.

```python
import numpy as np
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 2.0},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
spots = RT.spot_diagram(system, field=0.0, rings=8)
r_max = np.hypot(spots[:, 0], spots[:, 1]).max()
s1 = RT.seidel_coefficients(system)["total"]["S_I"]
third = abs(s1) / (2.0 * RT.paraxial_trace(system)["na_image"])
print(r_max, third)                                  # 約 0.00087 mm
assert spots.shape == (217, 2)
assert abs(r_max - third) / third < 0.005
```

## 関連 / Related

- [ray_fan](ray_fan.md)
- [trace_rays](trace_rays.md)
- [seidel_coefficients](seidel_coefficients.md)
