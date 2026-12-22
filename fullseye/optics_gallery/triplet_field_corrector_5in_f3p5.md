# 像面補正レンズつき 3 枚玉 EFL 5 in、f/3.5、半画角 9.65° / Triplet with field corrector, EFL 5 in, f/3.5, 9.65 deg half field

処方: [`triplet_field_corrector_5in_f3p5.json`](triplet_field_corrector_5in_f3p5.json)(`raytrace.lens_system(**doc["lens_system"])` にそのまま渡せる)。 種類 `triplet_with_field_corrector`、面 11 枚。
Prescription: [`triplet_field_corrector_5in_f3p5.json`](triplet_field_corrector_5in_f3p5.json) (pass `doc["lens_system"]` to `raytrace.lens_system`). Kind `triplet_with_field_corrector`, 11 surfaces.

## 用途 / Use

3 枚玉の後ろ、像面の近くに負の像面補正レンズ(field flattener)を置いた形。Petzval 和を小さくして像面を平らにする。

A triplet followed by a negative field corrector near the image, which lowers the Petzval sum and flattens the field.

## 出典 / Sources

- M. Laikin, Lens Design, 4th ed., CRC Press, Boca Raton, 2007 (ISBN 978-0-8493-8278-9), p. 66 ('5-in. focal length, f/3.5 lens with field corrector'); surface data as transcribed from the book in the optiland sample set (optiland.samples, MIT licence); not re-checked against the printed page here
- 硝材 / glass: N-SK16 by name; F5 (lead flint) and N-SK4 by their Sellmeier constants (SCHOTT Zemax catalog 2017-01-20b, as mirrored in the refractiveindex.info database (CC0 1.0)).

数値(R・間隔・硝材・焦点距離)は事実として写した。出典の文章・図は写していない。 Numbers are copied as facts; no text or figure of the sources is reproduced.

## 公表値と検算 / Published values and the check

| 量 / quantity | 公表 / published | 実測 / computed (paraxial, 0.5876 µm) |
|---|---|---|
| EFL (mm) | 127.000 | 127.058 |
| BFL (mm) | - | 29.742 |
| F 値 / F-number | 3.5 | 3.500 |
| 第 1 面 → 像面 / first vertex to image (mm) | - | 158.024 |

- 公表値の種類 / kind of the published EFL: 公称値(表題の焦点距離) / nominal (focal length in the title)
- 許容差 / tolerance: ±0.2387 mm(相対 1.9e-03)= 硝材 0.2017 + 印刷の桁 0.0370 / ±0.2387 mm = glass 0.2017 + printed digits 0.0370
- 差 / difference: EFL +0.0581 mm(相対 +4.6e-04)

許容差は試験 `tests/test_optics_gallery_2026_12_22.py` がその場で測る: 硝材の屈折率を 1 枚ずつ +2e-4 (カタログの版や代替の硝材の差の上限として)ずらした EFL の変化の和、R と間隔を出典の最後の桁の半分ずらした変化の和、数値で公表された EFL はその最後の桁の半分。第 1 の屈折面の R を 2 % 変えた処方がこの許容差から外れることも確かめる(許容差が緩すぎない)。 The tolerance is measured by the test: the summed EFL change for a +2e-4 index shift of each glass, for half the last printed digit of every R and spacing, and half the last digit of a numerically published EFL; a 2 % change of the first powered radius must fall outside it.

## 注記 / Notes

- source in inches; every length here is x 25.4 (mm)
- stop semi-aperture 'ap' is derived here from the published F-number (or entrance-pupil diameter); other clear apertures are left to the ray trace (the sources' clear diameters are not transcribed)

## 図の作り方 / Drawing it

```python
import importlib.util, json, os
import raytrace as RT, optdraw as OD

gallery = os.path.join(importlib.util.find_spec("fullseye").submodule_search_locations[0], "optics_gallery")
with open(os.path.join(gallery, "triplet_field_corrector_5in_f3p5.json"), encoding="utf-8") as fh:
    doc = json.load(fh)
system = RT.lens_system(**doc["lens_system"])
p = RT.paraxial_trace(system)
print(round(p["efl"], 3), round(p["bfl"], 3))                # 127.058 29.742
d = OD.lens_section_drawing(system)                          # 鏡の系は折り返しの投影図 / folded view for mirrors
with open("triplet_field_corrector_5in_f3p5.svg", "w", encoding="utf-8") as fh:
    fh.write(OD.drawing_svg(d))
assert d["values"]["rays_vignetted"] == 0
```

ガラスは N-SK16 / F5 / N-SK4。
