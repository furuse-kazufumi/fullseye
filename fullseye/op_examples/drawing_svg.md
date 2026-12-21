# drawing_svg — 図を SVG に書く / Write a drawing as SVG

op: `optdraw.drawing_svg` · 例 1 本 / 1 examples

## 断面図を実寸の SVG に / Layout to a true-scale SVG

やりたいこと: 断面図を実寸の SVG に。`drawing_svg` を使う走る例(コピーしてそのまま動く)。
Task: Layout to a true-scale SVG with `drawing_svg` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD

svg = OD.drawing_svg(OD.lens_section_drawing(system))
open("singlet.svg", "w", encoding="utf-8").write(svg)   # paper size = drawing x scale: prints to scale at 100 %
assert svg.startswith("<?xml") or svg.startswith("<svg")
```

## 関連 / Related

- [svg_entities](svg_entities.md)
- [drawing_dxf](drawing_dxf.md)
- [lens_section_drawing](lens_section_drawing.md)
- [lens_element_drawing](lens_element_drawing.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
