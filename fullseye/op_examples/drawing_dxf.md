# drawing_dxf — 図を DXF(CAD)に書く / Write a drawing as DXF for CAD

op: `optdraw.drawing_dxf` · 例 1 本 / 1 examples

DXF の文字は ASCII と ⌀ ° ± だけ(それ以外は ValueError、∞ は INF)。

## 製作図を DXF R12 に / Element drawing to DXF R12

やりたいこと: 製作図を DXF R12 に。`drawing_dxf` を使う走る例(コピーしてそのまま動く)。
Task: Element drawing to DXF R12 with `drawing_dxf` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD

dxf = OD.drawing_dxf(OD.lens_element_drawing(system))
open("singlet_element.dxf", "w", encoding="ascii", newline="").write(dxf)   # 1 unit = 1 mm, layers and line types
assert "EOF" in dxf
```

## 関連 / Related

- [dxf_entities](dxf_entities.md)
- [drawing_svg](drawing_svg.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
