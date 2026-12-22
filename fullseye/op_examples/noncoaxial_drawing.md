# noncoaxial_drawing — 鏡・傾き・折り返しのある光学系の図 / Folded, tilted or mirrored optics layout

op: `optdraw.noncoaxial_drawing` · 例 6 本 / 6 examples

## 45° の鏡で折った単レンズ / A singlet folded by a 45° mirror

やりたいこと: 45° の鏡で折った単レンズ。`noncoaxial_drawing` を使う走る例(コピーしてそのまま動く)。
Task: A singlet folded by a 45° mirror with `noncoaxial_drawing` (runnable as is).

```python
import raytrace3d as R3
import optdraw as OD

system = R3.noncoaxial_example("folded_singlet")
d = OD.noncoaxial_drawing(system)
open("folded_singlet.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert d["entities"]
```

## 潜望鏡(鏡 2 枚)を横から / A periscope seen from the side

やりたいこと: 潜望鏡(鏡 2 枚)を横から。`noncoaxial_drawing` を使う走る例(コピーしてそのまま動く)。
Task: A periscope seen from the side with `noncoaxial_drawing` (runnable as is).

```python
import raytrace3d as R3
import optdraw as OD

d = OD.noncoaxial_drawing(R3.noncoaxial_example("periscope"), view="yz", rotate_deg=90)
assert d["entities"]
```

## 傾いたレンズを lens_section_drawing に渡す / Tilted lens handed over automatically

やりたいこと: 傾いたレンズを lens_section_drawing に渡す。`noncoaxial_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Tilted lens handed over automatically with `noncoaxial_drawing` (runnable as is).

```python
import raytrace as RT
import optdraw as OD

system = RT.lens_system([{"R": 50.0, "t": 5.0, "n": "BK7", "ap": 10.0, "tilt": (2.0, 0.0)},
                         {"R": -50.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0, field=1.0)
d = OD.lens_section_drawing(system)                  # routed to noncoaxial_drawing
print(d["name"])                                     # noncoaxial_layout
assert d["name"] == "noncoaxial_layout"
```

## 同軸落射の撮像の光路(45° の半透鏡) / Imaging path of a coaxial epi-illumination lens

やりたいこと: 同軸落射の撮像の光路(45° の半透鏡)。`noncoaxial_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Imaging path of a coaxial epi-illumination lens with `noncoaxial_drawing` (runnable as is).

```python
import raytrace3d as R3
import optdraw as OD

d = OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"))   # 45° plate in the imaging path
open("epi_beamsplitter.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert d["entities"]
```

## シャインプルーフ(像面を傾ける) / Scheimpflug: tilted image plane

やりたいこと: シャインプルーフ(像面を傾ける)。`noncoaxial_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Scheimpflug: tilted image plane with `noncoaxial_drawing` (runnable as is).

```python
import raytrace3d as R3
import optdraw as OD

d = OD.noncoaxial_drawing(R3.noncoaxial_example("scheimpflug"))
open("scheimpflug.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert d["entities"]
```

## 軸外し放物面鏡と傾いた平板 / Off-axis parabola and a tilted plate

やりたいこと: 軸外し放物面鏡と傾いた平板。`noncoaxial_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Off-axis parabola and a tilted plate with `noncoaxial_drawing` (runnable as is).

```python
import raytrace3d as R3
import optdraw as OD

for name in ("off_axis_parabola", "tilted_plate"):
    d = OD.noncoaxial_drawing(R3.noncoaxial_example(name))
    open(name + ".dxf", "w", encoding="ascii", newline="").write(OD.drawing_dxf(d))
    assert d["entities"]
```

## 関連 / Related

- [lens_section_drawing](lens_section_drawing.md)
- [drawing_svg](drawing_svg.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/noncoaxial-optics.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_noncoaxial_optics.py
