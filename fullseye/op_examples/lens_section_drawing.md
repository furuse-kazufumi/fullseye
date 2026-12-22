# lens_section_drawing — レンズの断面図(複数枚でも 1 枚の図) / Lens cross-section layout

op: `optdraw.lens_section_drawing` · 例 5 本 / 5 examples

鏡・傾き・偏心のある処方と `raytrace3d.noncoaxial_system` の系は `noncoaxial_drawing` の投影図を返す(投影図は縁の厚さを確かめない)。縁の厚さが有効径で負になる処方を ValueError で断るのは、鏡・傾き・偏心の無い `raytrace.lens_system` の表を渡した時だけ。

## 単レンズの断面図を SVG と DXF に / Single lens to SVG and DXF

やりたいこと: 単レンズの断面図を SVG と DXF に。`lens_section_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Single lens to SVG and DXF with `lens_section_drawing` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD

d = OD.lens_section_drawing(system)
open("singlet.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
open("singlet.dxf", "w", encoding="ascii", newline="").write(OD.drawing_dxf(d))
print(round(d["values"]["efl"], 2))                  # 100.0
assert abs(d["values"]["efl"] - 100.0) < 0.5
```

## 複数枚のレンズ(3 枚玉)の断面図 / Multi-element lens (Cooke triplet) layout

やりたいこと: 複数枚のレンズ(3 枚玉)の断面図。`lens_section_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Multi-element lens (Cooke triplet) layout with `lens_section_drawing` (runnable as is).

```python
import raytrace as RT

# Cooke triplet (SK16 / F2 / SK16): R, thickness to the next surface, medium after the surface, clear semi-aperture
system = RT.lens_system([
    {"R": 21.48, "t": 2.0, "n": "SK16", "ap": 6.5}, {"R": -124.1, "t": 5.26, "n": 1.0, "ap": 6.5},
    {"R": -19.1, "t": 1.25, "n": "F2", "ap": 5.0}, {"R": 22.0, "t": 4.69, "n": 1.0, "ap": 5.0},
    {"R": 328.9, "t": 2.25, "n": "SK16", "ap": 6.0}, {"R": -16.7, "t": None, "n": 1.0, "ap": 6.0},
], stop=3, field=10.0)
import optdraw as OD

d = OD.lens_section_drawing(system, fields=[0.0, 7.0, 10.0])   # rays of three fields, coloured by field
open("triplet_section.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
print(round(d["values"]["efl"], 2))                  # about 50.5
assert 45.0 < d["values"]["efl"] < 55.0
```

## 非球面を含むレンズの断面図 / Layout of a lens with an asphere

やりたいこと: 非球面を含むレンズの断面図。`lens_section_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Layout of a lens with an asphere with `lens_section_drawing` (runnable as is).

```python
import raytrace as RT

# first surface: conic k = -0.6 plus even terms A4, A6, A8 ("asph" starts at the r^4 term)
system = RT.lens_system([{"R": 30.0, "t": 6.0, "n": "BK7", "ap": 10.0, "k": -0.6, "asph": [0.0, -2e-6, 1e-9]},
                         {"R": -200.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0, field=3.0)
import optdraw as OD

d = OD.lens_section_drawing(system)                  # the asphere's sag is drawn from its conic + A4.. terms
assert d["values"]["efl"] > 0
```

## 物体側テレセントリックレンズの断面図 / Object-side telecentric lens layout

やりたいこと: 物体側テレセントリックレンズの断面図。`lens_section_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Object-side telecentric lens layout with `lens_section_drawing` (runnable as is).

```python
import telecentric as TC
import optdraw as OD

# 等凸の単レンズの後側焦点に絞り(物体側の主光線が光軸に平行) / equiconvex singlet, stop at the back focal point
system = TC.telecentric_lens("object", focal_mm=100.0, magnification=-0.5)
d = OD.lens_section_drawing(system)
open("telecentric_object.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert abs(d["values"]["efl"] - 100.0) < 1.0
```

## 両側テレセントリック(2 枚)の断面図 / Bi-telecentric two-lens layout

やりたいこと: 両側テレセントリック(2 枚)の断面図。`lens_section_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Bi-telecentric two-lens layout with `lens_section_drawing` (runnable as is).

```python
import telecentric as TC
import optdraw as OD

system = TC.telecentric_lens("bi", focal_mm=100.0, magnification=-0.5)   # afocal: EFL is infinite
d = OD.lens_section_drawing(system)
open("telecentric_bi.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert d["entities"]
```

## 関連 / Related

- [lens_system](lens_system.md)
- [lens_element_drawing](lens_element_drawing.md)
- [noncoaxial_drawing](noncoaxial_drawing.md)
- [drawing_svg](drawing_svg.md)
- [drawing_dxf](drawing_dxf.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
