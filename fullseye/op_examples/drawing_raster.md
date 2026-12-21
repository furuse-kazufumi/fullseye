# drawing_raster — 図を画像(PNG)にする / Render a drawing to an image

op: `optdraw.drawing_raster` · 例 1 本 / 1 examples

matplotlib が要る(任意の依存)。

## 断面図を PNG に / Layout to PNG

やりたいこと: 断面図を PNG に。`drawing_raster` を使う走る例(コピーしてそのまま動く)。
Task: Layout to PNG with `drawing_raster` (runnable as is).

```python
# requires: matplotlib
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD
from PIL import Image

img = OD.drawing_raster(OD.lens_section_drawing(system), dpi=150)   # uint8 RGB array
Image.fromarray(img).save("singlet.png")
assert img.ndim == 3 and img.shape[2] == 3
```

## 関連 / Related

- [drawing_svg](drawing_svg.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
