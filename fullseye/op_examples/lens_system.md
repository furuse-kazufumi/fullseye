# lens_system — 処方(レンズの面の表)を組む / Build a lens prescription

op: `raytrace.lens_system` · 例 4 本 / 4 examples

各面は `R`(曲率半径 mm、平面は `float("inf")`)・`t`(次の面までの厚さ mm、最後の `None` は焦点に像面を置く。数を書くとその距離)・`n`(面の後ろの媒質: ガラス名か屈折率、空気は 1.0)・`ap`(有効半径 mm)。非球面は `k`(円錐係数)と `asph`(r^4 から始まる偶数次の係数)。

## 単レンズの処方 / A single lens

やりたいこと: 単レンズの処方。`lens_system` を使う走る例(コピーしてそのまま動く)。
Task: A single lens with `lens_system` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
print(round(RT.paraxial_trace(system)["efl"], 2))   # 100.0 mm
assert abs(RT.paraxial_trace(system)["efl"] - 100.0) < 0.5
```

## 3 枚玉(Cooke triplet)の処方 / A three-element Cooke triplet

やりたいこと: 3 枚玉(Cooke triplet)の処方。`lens_system` を使う走る例(コピーしてそのまま動く)。
Task: A three-element Cooke triplet with `lens_system` (runnable as is).

```python
import raytrace as RT

# Cooke triplet (SK16 / F2 / SK16): R, thickness to the next surface, medium after the surface, clear semi-aperture
system = RT.lens_system([
    {"R": 21.48, "t": 2.0, "n": "SK16", "ap": 6.5}, {"R": -124.1, "t": 5.26, "n": 1.0, "ap": 6.5},
    {"R": -19.1, "t": 1.25, "n": "F2", "ap": 5.0}, {"R": 22.0, "t": 4.69, "n": 1.0, "ap": 5.0},
    {"R": 328.9, "t": 2.25, "n": "SK16", "ap": 6.0}, {"R": -16.7, "t": None, "n": 1.0, "ap": 6.0},
], stop=3, field=10.0)
efl = RT.paraxial_trace(system)["efl"]
print(round(efl, 2))                                 # about 50.5 mm
assert 45.0 < efl < 55.0
```

## 接合レンズ(貼り合わせ)の処方 / A cemented doublet

やりたいこと: 接合レンズ(貼り合わせ)の処方。`lens_system` を使う走る例(コピーしてそのまま動く)。
Task: A cemented doublet with `lens_system` (runnable as is).

```python
import raytrace as RT

# cemented doublet (接合レンズ): BK7 then F2 glued at R = -44.64 (no air gap = one cemented group)
system = RT.lens_system([{"R": 61.47, "t": 6.0, "n": "BK7", "ap": 12.5},
                         {"R": -44.64, "t": 2.5, "n": "F2", "ap": 12.5},
                         {"R": -129.0, "t": None, "n": 1.0, "ap": 12.5}], stop=0, field=2.0)
assert RT.paraxial_trace(system)["efl"] > 0
```

## 非球面の面を持つ処方 / A prescription with an aspheric surface

やりたいこと: 非球面の面を持つ処方。`lens_system` を使う走る例(コピーしてそのまま動く)。
Task: A prescription with an aspheric surface with `lens_system` (runnable as is).

```python
import raytrace as RT

# first surface: conic k = -0.6 plus even terms A4, A6, A8 ("asph" starts at the r^4 term)
system = RT.lens_system([{"R": 30.0, "t": 6.0, "n": "BK7", "ap": 10.0, "k": -0.6, "asph": [0.0, -2e-6, 1e-9]},
                         {"R": -200.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0, field=3.0)
assert RT.paraxial_trace(system)["efl"] > 0
```

## 関連 / Related

- [lens_section_drawing](lens_section_drawing.md)
- [lens_element_drawing](lens_element_drawing.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
