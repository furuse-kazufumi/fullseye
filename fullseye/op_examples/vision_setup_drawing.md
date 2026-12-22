# vision_setup_drawing — 撮像系(カメラ・照明)の設置図 / Machine-vision setup drawing

op: `optdraw.vision_setup_drawing` · 例 3 本 / 3 examples

鏡筒とカメラ本体の大きさは仮の寸法(`barrel_diameter_mm`・`body_mm` で変える)。

## リング照明と同軸照明 / Ring light plus coaxial light

やりたいこと: リング照明と同軸照明。`vision_setup_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Ring light plus coaxial light with `vision_setup_drawing` (runnable as is).

```python
import optscene as OS

sensor = OS.sensor_spec(pixel_um=3.45, resolution=(1024, 768))
lens = OS.lens_spec(focal_mm=25.0, f_number=4.0, working_distance_mm=200.0)
part = [OS.scene_box((0.0, 0.0, 4.0), (12.0, 8.0, 4.0))]
import optdraw as OD

lay = OS.vision_layout(sensor, lens, [OS.light_spec("ring", radius_mm=70.0, height_mm=60.0),
                                      OS.light_spec("coaxial", radius_mm=30.0, height_mm=150.0)], scene=part)
d = OD.vision_setup_drawing(lay)                     # side and top views
open("setup_ring.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert d["entities"]
```

## ドーム照明を側面図だけ / Dome light, side view only

やりたいこと: ドーム照明を側面図だけ。`vision_setup_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Dome light, side view only with `vision_setup_drawing` (runnable as is).

```python
import optscene as OS

sensor = OS.sensor_spec(pixel_um=3.45, resolution=(1024, 768))
lens = OS.lens_spec(focal_mm=25.0, f_number=4.0, working_distance_mm=200.0)
part = [OS.scene_box((0.0, 0.0, 4.0), (12.0, 8.0, 4.0))]
import optdraw as OD

lay = OS.vision_layout(sensor, lens, [OS.light_spec("dome", radius_mm=80.0, height_mm=70.0)], scene=part)
d = OD.vision_setup_drawing(lay, view="side")
assert d["entities"]
```

## バー照明とバックライトを別々の図に / Bar light and backlight as two drawings

やりたいこと: バー照明とバックライトを別々の図に。`vision_setup_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Bar light and backlight as two drawings with `vision_setup_drawing` (runnable as is).

```python
import optscene as OS

sensor = OS.sensor_spec(pixel_um=3.45, resolution=(1024, 768))
lens = OS.lens_spec(focal_mm=25.0, f_number=4.0, working_distance_mm=200.0)
part = [OS.scene_box((0.0, 0.0, 4.0), (12.0, 8.0, 4.0))]
import optdraw as OD

for name, light in (("bar", OS.light_spec("bar", radius_mm=90.0, height_mm=25.0)),
                    ("backlight", OS.light_spec("backlight", radius_mm=40.0, height_mm=30.0, n=12))):
    d = OD.vision_setup_drawing(OS.vision_layout(sensor, lens, [light], scene=part))
    open("setup_%s.dxf" % name, "w", encoding="ascii", newline="").write(OD.drawing_dxf(d))
    assert d["entities"]
```

## 関連 / Related

- [drawing_svg](drawing_svg.md)
- [drawing_dxf](drawing_dxf.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
