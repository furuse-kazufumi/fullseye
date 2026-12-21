# dxf_entities — DXF の図を読み戻す / Read a written DXF back

op: `optdraw.dxf_entities` · 例 1 本 / 1 examples

## DXF の線と文字の数を数える / Count the lines and texts of a DXF

やりたいこと: DXF の線と文字の数を数える。`dxf_entities` を使う走る例(コピーしてそのまま動く)。
Task: Count the lines and texts of a DXF with `dxf_entities` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD

back = OD.dxf_entities(OD.drawing_dxf(OD.lens_section_drawing(system)))
print(len(back["entities"]))
assert len(back["entities"]) > 0
```

## 関連 / Related

- [drawing_dxf](drawing_dxf.md)
- [svg_entities](svg_entities.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
