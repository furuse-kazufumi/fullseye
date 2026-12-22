# svg_entities — SVG の図を読み戻す / Read a written SVG back

op: `optdraw.svg_entities` · 例 1 本 / 1 examples

## 書いた SVG から EFL の寸法を読み戻す / Read the EFL dimension back

やりたいこと: 書いた SVG から EFL の寸法を読み戻す。`svg_entities` を使う走る例(コピーしてそのまま動く)。
Task: Read the EFL dimension back with `svg_entities` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD

d = OD.lens_section_drawing(system)
ents = OD.svg_entities(OD.drawing_svg(d))["entities"]
efl = [e["text"] for e in ents if e["type"] == "text" and e.get("tag") == "dim:EFL"]   # EFL の寸法線の文字
print(efl)                                           # ['EFL 100.00']
assert efl == ["EFL 100.00"]
```

## 関連 / Related

- [drawing_svg](drawing_svg.md)
- [dxf_entities](dxf_entities.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
